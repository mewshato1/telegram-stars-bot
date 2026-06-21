"""
Full web dashboard + REST API.
Charts via Chart.js CDN, cohort analysis, revenue graphs.
Rate-limited: 10 req/min per IP.

Dashboard:  GET /            (HTML with charts)
REST API:   GET /api/stats
            GET /api/orders?limit=N
            GET /api/users?limit=N
            GET /api/cohorts
            GET /api/revenue?days=30
            POST /api/orders/create  (for resellers)
"""
import asyncio, json, logging, time
from collections import defaultdict
from aiohttp import web
from database.db import Database
from services.rates import get_rates, bal_str

logger = logging.getLogger(__name__)

_ip_requests: dict[str, list[float]] = defaultdict(list)
_RATE_LIMIT = 10
_RATE_WINDOW = 60


@web.middleware
async def rate_limit_middleware(request, handler):
    ip = request.remote or "unknown"
    now = time.time()
    _ip_requests[ip] = [t for t in _ip_requests[ip] if now - t < _RATE_WINDOW]
    if len(_ip_requests[ip]) >= _RATE_LIMIT:
        return web.json_response({"error": "rate_limit"}, status=429)
    _ip_requests[ip].append(now)
    return await handler(request)


def _check_token(request, secret):
    token = request.query.get("token", "") or request.headers.get("X-API-Key", "")
    return token == secret


def create_dashboard_app(db: Database, secret: str) -> web.Application:

    # ── API Endpoints ──

    async def api_stats(request):
        if not _check_token(request, secret):
            return web.json_response({"error": "unauthorized"}, status=403)
        stats = await db.get_stats()
        rates = get_rates()
        # Today deposits
        cur = await db.db.execute(
            "SELECT COUNT(*) as cnt, COALESCE(SUM(amount_usd),0) as total FROM deposits WHERE status='completed' AND created_at > date('now')")
        dep = dict(await cur.fetchone())
        return web.json_response({**stats, "rates": rates, "deposits_today": dep})

    async def api_orders(request):
        if not _check_token(request, secret):
            return web.json_response({"error": "unauthorized"}, status=403)
        limit = int(request.query.get("limit", "50"))
        cur = await db.db.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT ?", (limit,))
        return web.json_response([dict(r) for r in await cur.fetchall()])

    async def api_users(request):
        if not _check_token(request, secret):
            return web.json_response({"error": "unauthorized"}, status=403)
        limit = int(request.query.get("limit", "50"))
        cur = await db.db.execute(
            "SELECT user_id, username, first_name, balance, total_orders, total_spent, total_topup_usd, registered_at, lang FROM users ORDER BY total_spent DESC LIMIT ?", (limit,))
        return web.json_response([dict(r) for r in await cur.fetchall()])

    async def api_revenue(request):
        """Daily revenue for last N days."""
        if not _check_token(request, secret):
            return web.json_response({"error": "unauthorized"}, status=403)
        days = int(request.query.get("days", "30"))
        cur = await db.db.execute("""
            SELECT date(created_at) as day, COUNT(*) as orders, COALESCE(SUM(price_usd),0) as usd
            FROM orders WHERE status='completed' AND created_at > date('now', ?)
            GROUP BY day ORDER BY day
        """, (f"-{days} days",))
        return web.json_response([dict(r) for r in await cur.fetchall()])

    async def api_cohorts(request):
        """Weekly cohort analysis: registration week → purchases in weeks 1-4."""
        if not _check_token(request, secret):
            return web.json_response({"error": "unauthorized"}, status=403)
        # Get users with registration week
        cur = await db.db.execute("""
            SELECT
                strftime('%Y-W%W', u.registered_at) as cohort,
                COUNT(DISTINCT u.user_id) as users,
                COUNT(DISTINCT CASE WHEN o.id IS NOT NULL THEN u.user_id END) as buyers,
                COUNT(o.id) as orders,
                COALESCE(SUM(o.price_usd),0) as revenue
            FROM users u
            LEFT JOIN orders o ON u.user_id = o.user_id AND o.status = 'completed'
            WHERE u.registered_at > date('now', '-90 days')
            GROUP BY cohort
            ORDER BY cohort DESC
            LIMIT 12
        """)
        cohorts = [dict(r) for r in await cur.fetchall()]
        # Add conversion rate
        for c in cohorts:
            c["conversion"] = round(c["buyers"] / c["users"] * 100, 1) if c["users"] else 0
            c["avg_revenue"] = round(c["revenue"] / c["buyers"], 2) if c["buyers"] else 0
        return web.json_response(cohorts)

    async def api_funnel(request):
        """Conversion funnel: registered → topped up → bought."""
        if not _check_token(request, secret):
            return web.json_response({"error": "unauthorized"}, status=403)
        total = await db.get_users_count()
        cur1 = await db.db.execute("SELECT COUNT(DISTINCT user_id) as n FROM deposits WHERE status='completed'")
        topped_up = (await cur1.fetchone())["n"]
        cur2 = await db.db.execute("SELECT COUNT(DISTINCT user_id) as n FROM orders WHERE status='completed'")
        bought = (await cur2.fetchone())["n"]
        cur3 = await db.db.execute("SELECT COUNT(DISTINCT user_id) as n FROM orders WHERE status='completed' GROUP BY user_id HAVING COUNT(*) > 1")
        repeat = len(await cur3.fetchall())
        return web.json_response({
            "registered": total, "topped_up": topped_up,
            "purchased": bought, "repeat_buyers": repeat,
        })

    # ── REST API for resellers ──

    async def api_create_order(request):
        """POST /api/orders/create — reseller creates order via API."""
        if not _check_token(request, secret):
            return web.json_response({"error": "unauthorized"}, status=403)
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"error": "invalid_json"}, status=400)
        required = ["user_id", "order_type", "target_username"]
        for f in required:
            if f not in data:
                return web.json_response({"error": f"missing_{f}"}, status=400)
        from database.db import OrderType
        otype = data["order_type"]
        if otype not in ("stars", "premium"):
            return web.json_response({"error": "invalid_order_type"}, status=400)
        amount = data.get("amount", 0)
        months = data.get("duration_months", 0)
        price_usd = data.get("price_usd", 0)
        oid = await db.create_order(
            user_id=int(data["user_id"]),
            order_type=OrderType.STARS if otype == "stars" else OrderType.PREMIUM,
            target_username=data["target_username"],
            price_rub=round(price_usd * get_rates()["usd_rub"], 2),
            price_usd=price_usd,
            amount=amount,
            duration_months=months,
        )
        return web.json_response({"ok": True, "order_id": oid})

    # ── HTML Dashboard ──

    async def index(request):
        if not _check_token(request, secret):
            return web.Response(text="403 Forbidden", status=403)
        token = request.query.get("token", "")
        stats = await db.get_stats()
        rates = get_rates()
        cur = await db.db.execute(
            "SELECT COUNT(*) as cnt, COALESCE(SUM(amount_usd),0) as total FROM deposits WHERE status='completed' AND created_at > date('now')")
        dep_today = dict(await cur.fetchone())

        html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Stars Bot Dashboard</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4"></script>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#0d1117;color:#c9d1d9;padding:20px;max-width:1200px;margin:0 auto}}
h1{{color:#58a6ff;margin-bottom:8px;font-size:28px}}
.subtitle{{color:#8b949e;margin-bottom:24px;font-size:14px}}
h2{{color:#c9d1d9;margin:28px 0 12px;font-size:18px;border-bottom:1px solid #21262d;padding-bottom:8px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-bottom:24px}}
.card{{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:16px}}
.card .n{{font-size:22px;font-weight:700;color:#58a6ff}}.card .l{{color:#8b949e;font-size:12px;margin-top:4px}}
.charts{{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:24px}}
.chart-box{{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:16px}}
@media(max-width:768px){{.charts{{grid-template-columns:1fr}}}}
table{{width:100%;border-collapse:collapse;background:#161b22;border:1px solid #30363d;border-radius:10px;overflow:hidden;font-size:13px;margin-bottom:16px}}
th{{background:#21262d;padding:10px;text-align:left;color:#8b949e}}
td{{padding:8px 10px;border-top:1px solid #21262d}}
.ok{{color:#3fb950}}.warn{{color:#d29922}}.err{{color:#f85149}}
.tabs{{display:flex;gap:8px;margin-bottom:16px}}
.tab{{padding:8px 16px;background:#21262d;border:1px solid #30363d;border-radius:6px;cursor:pointer;color:#8b949e;font-size:13px}}
.tab.active{{background:#58a6ff;color:#0d1117;border-color:#58a6ff}}
</style></head><body>
<h1>⭐ Stars Bot Dashboard</h1>
<p class="subtitle">Real-time analytics</p>

<div class="cards">
<div class="card"><div class="n">{stats['total_users']}</div><div class="l">Users</div></div>
<div class="card"><div class="n">{stats['completed_orders']}</div><div class="l">Orders</div></div>
<div class="card"><div class="n">{stats['total_revenue']:.0f}₽</div><div class="l">Revenue</div></div>
<div class="card"><div class="n">{stats['pending_orders']}</div><div class="l">Pending</div></div>
<div class="card"><div class="n">{stats['referred_users']}</div><div class="l">Referrals</div></div>
<div class="card"><div class="n">{dep_today['cnt']}/{dep_today['total']:.1f}$</div><div class="l">Deposits today</div></div>
<div class="card"><div class="n">{rates['usd_rub']:.2f}</div><div class="l">USD/RUB</div></div>
<div class="card"><div class="n">{rates['ton_usd']:.3f}</div><div class="l">TON/USD</div></div>
</div>

<div class="charts">
<div class="chart-box"><canvas id="revenueChart"></canvas></div>
<div class="chart-box"><canvas id="funnelChart"></canvas></div>
<div class="chart-box"><canvas id="ordersChart"></canvas></div>
<div class="chart-box"><canvas id="cohortChart"></canvas></div>
</div>

<h2>Cohort Analysis</h2>
<table id="cohortTable"><tr><th>Cohort</th><th>Users</th><th>Buyers</th><th>Conv%</th><th>Orders</th><th>Revenue$</th><th>Avg$/buyer</th></tr></table>

<h2>Recent Orders</h2>
<table id="ordersTable"><tr><th>#</th><th>Type</th><th>To</th><th>$</th><th>Status</th><th>Date</th></tr></table>

<h2>Top Users</h2>
<table id="usersTable"><tr><th>User</th><th>Orders</th><th>Spent</th><th>Balance</th></tr></table>

<script>
const TOKEN = '{token}';
const API = (path) => path + (path.includes('?') ? '&' : '?') + 'token=' + TOKEN;
const colors = {{blue:'#58a6ff',green:'#3fb950',yellow:'#d29922',red:'#f85149',purple:'#bc8cff',gray:'#8b949e'}};
Chart.defaults.color = '#8b949e';
Chart.defaults.borderColor = '#21262d';

async function loadAll() {{
    // Revenue chart
    const rev = await fetch(API('/api/revenue?days=30')).then(r=>r.json());
    new Chart(document.getElementById('revenueChart'), {{
        type:'line', data:{{
            labels: rev.map(r=>r.day.slice(5)),
            datasets:[{{label:'Revenue $',data:rev.map(r=>r.usd),borderColor:colors.blue,backgroundColor:colors.blue+'33',fill:true,tension:.3}},
                      {{label:'Orders',data:rev.map(r=>r.orders),borderColor:colors.green,yAxisID:'y1',tension:.3}}]
        }}, options:{{plugins:{{title:{{display:true,text:'Daily Revenue (30d)'}}}},scales:{{y:{{position:'left'}},y1:{{position:'right',grid:{{display:false}}}}}}}}
    }});

    // Funnel
    const fn = await fetch(API('/api/funnel')).then(r=>r.json());
    new Chart(document.getElementById('funnelChart'), {{
        type:'bar', data:{{
            labels:['Registered','Topped Up','Purchased','Repeat'],
            datasets:[{{data:[fn.registered,fn.topped_up,fn.purchased,fn.repeat_buyers],
                backgroundColor:[colors.blue,colors.yellow,colors.green,colors.purple]}}]
        }}, options:{{indexAxis:'y',plugins:{{title:{{display:true,text:'Conversion Funnel'}},legend:{{display:false}}}}}}
    }});

    // Orders by day (bar)
    new Chart(document.getElementById('ordersChart'), {{
        type:'bar', data:{{
            labels:rev.map(r=>r.day.slice(5)),
            datasets:[{{label:'Orders',data:rev.map(r=>r.orders),backgroundColor:colors.green+'88'}}]
        }}, options:{{plugins:{{title:{{display:true,text:'Orders/day'}}}}}}
    }});

    // Cohorts
    const co = await fetch(API('/api/cohorts')).then(r=>r.json());
    const ct = document.getElementById('cohortTable');
    co.forEach(c => {{
        ct.innerHTML += `<tr><td>${{c.cohort}}</td><td>${{c.users}}</td><td>${{c.buyers}}</td><td>${{c.conversion}}%</td><td>${{c.orders}}</td><td>${{c.revenue.toFixed(2)}}</td><td>${{c.avg_revenue.toFixed(2)}}</td></tr>`;
    }});
    new Chart(document.getElementById('cohortChart'), {{
        type:'bar', data:{{
            labels:co.map(c=>c.cohort),
            datasets:[{{label:'Users',data:co.map(c=>c.users),backgroundColor:colors.blue+'88'}},
                      {{label:'Buyers',data:co.map(c=>c.buyers),backgroundColor:colors.green+'88'}}]
        }}, options:{{plugins:{{title:{{display:true,text:'Cohort: Users vs Buyers'}}}}}}
    }});

    // Orders table
    const ords = await fetch(API('/api/orders?limit=20')).then(r=>r.json());
    const ot = document.getElementById('ordersTable');
    ords.forEach(o => {{
        const cls = o.status==='completed'?'ok':o.status==='pending'?'warn':'err';
        const tp = o.order_type==='stars'?'⭐'+o.amount:'👑'+(o.duration_months||'')+'m';
        ot.innerHTML += `<tr><td>#${{o.id}}</td><td>${{tp}}</td><td>@${{o.target_username}}</td><td>${{(o.price_usd||0).toFixed(2)}}</td><td class="${{cls}}">${{o.status}}</td><td>${{(o.created_at||'').slice(0,16)}}</td></tr>`;
    }});

    // Users table
    const us = await fetch(API('/api/users?limit=10')).then(r=>r.json());
    const ut = document.getElementById('usersTable');
    us.forEach(u => {{
        ut.innerHTML += `<tr><td>@${{u.username||'—'}}</td><td>${{u.total_orders}}</td><td>${{(u.total_spent||0).toFixed(0)}}₽</td><td>${{(u.balance||0).toFixed(2)}}$</td></tr>`;
    }});
}}
loadAll();
</script></body></html>"""
        return web.Response(text=html, content_type="text/html")

    app = web.Application(middlewares=[rate_limit_middleware])
    app.router.add_get("/", index)
    app.router.add_get("/dashboard", index)
    # REST API
    app.router.add_get("/api/stats", api_stats)
    app.router.add_get("/api/orders", api_orders)
    app.router.add_get("/api/users", api_users)
    app.router.add_get("/api/revenue", api_revenue)
    app.router.add_get("/api/cohorts", api_cohorts)
    app.router.add_get("/api/funnel", api_funnel)
    app.router.add_post("/api/orders/create", api_create_order)
    return app


async def run_dashboard(db: Database, secret: str, port: int = 8080):
    app = create_dashboard_app(db, secret)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"Dashboard + API running on http://0.0.0.0:{port}")
    return runner
