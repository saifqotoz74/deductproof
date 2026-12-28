const view = document.getElementById('view');
const state = { kind: '', disputeStatus: 'all' };
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = n => (n < 0 ? '−' : '') + '$' + Math.abs(Number(n || 0)).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const date = d => d ? String(d).slice(0, 10) : '—';
const api = async (p, o) => { const r = await fetch(p, o); if (!r.ok) throw new Error(await r.text()); return r.json(); };

async function route() {
  const h = location.hash.replace(/^#\/?/, '') || 'overview';
  const [page, id] = h.split('/');
  document.querySelectorAll('#nav a').forEach(a => a.classList.toggle('active', a.dataset.route === page));
  view.innerHTML = '<div class="loading">Loading…</div>';
  try {
    if (page === 'overview') return overview();
    if (page === 'deductions') return deductions();
    if (page === 'claimants') return claimants();
    if (page === 'disputes') return disputes();
    if (page === 'dispute') return dispute(id);
  } catch (e) { view.innerHTML = `<div class="panel"><h3>Error</h3><p>${esc(e.message)}</p></div>`; }
}

async function overview() {
  const d = await api('/api/overview');
  const total = d.by_type.reduce((a, x) => a + x.value, 0) || 1;
  const colors = { error_charge: 'var(--crit)', refund: 'var(--high)', variance: 'var(--med)', adjustment: 'var(--low)' };
  view.innerHTML = `
    <div class="eyebrow">Deduction desk</div>
    <h1>What the platforms took, and which of it you can get back.</h1>
    <p class="sub">Every payout export is reconciled order by order: commission, marketing and fees are expected; error charges, refunds, adjustments and unexplained shortfalls are not. Contestable money is queued with the evidence each dispute needs.</p>
    <div class="kpis">
      <div class="kpi"><div class="n">${d.totals.orders}</div><div class="l">Orders reconciled</div><div class="h">${money(d.totals.sales)} in sales</div></div>
      <div class="kpi"><div class="n">${money(d.totals.contested)}</div><div class="l">Contestable deductions</div><div class="h">error charges, refunds, adjustments</div></div>
      <div class="kpi"><div class="n">${money(d.totals.variance)}</div><div class="l">Unexplained payout gaps</div><div class="h">reported ≠ expected</div></div>
      <div class="kpi"><div class="n">${money(d.disputes.recovered)}</div><div class="l">Recovered</div><div class="h">${d.disputes.won || 0} won · ${d.disputes.lost || 0} lost · ${d.disputes.open || 0} open</div></div>
    </div>
    <div class="grid2">
      <div class="panel">
        <h3>Latest deductions</h3>
        <table><thead><tr><th>Date</th><th>Order</th><th>Type</th><th>Customer</th><th class="num">Amount</th><th></th></tr></thead>
        <tbody>${d.recent.map(r => `<tr>
          <td class="mono">${esc(date(r.placed_at))}</td>
          <td><div class="t">${esc(r.order_id)}</div><div class="meta">${esc(r.store)} · ${esc(r.platform)}</div></td>
          <td><span class="tag">${esc(r.type)}</span>${r.contestable ? `<span class="sev ${esc(r.severity)}">${esc(r.severity)}</span>` : ''}</td>
          <td>${esc(r.customer || '—')}</td>
          <td class="num">${money(r.amount)}</td>
          <td>${r.contestable ? (r.dispute_id ? `<a class="btn ghost" href="#/dispute/${r.dispute_id}">open packet</a>` : `<button class="btn" onclick="openDispute(${r.id})">build dispute</button>`) : ''}</td>
        </tr>`).join('')}</tbody></table>
      </div>
      <div>
        <div class="panel"><h3>Where the money goes</h3>
          <div class="bar">${d.by_type.map(t => `<span style="width:${(t.value / total * 100).toFixed(1)}%;background:${colors[t.type] || 'var(--low)'}" title="${esc(t.type)}"></span>`).join('')}</div>
          ${d.by_type.map(t => `<div class="row" style="justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--rule)"><span><span class="tag">${esc(t.type)}</span> ${t.n}</span><span class="mono">${money(t.value)}</span></div>`).join('')}
        </div>
        <div class="panel"><h3>Repeat claimants</h3>
          ${d.repeat_claimants.map(c => `<div class="item" onclick="location.hash='#/claimants'"><div class="t">${esc(c.customer)}</div><div class="m">${esc(c.address)} · ${c.claims} claims · ${money(c.contested_value)}</div></div>`).join('') || '<div class="empty">None yet.</div>'}
        </div>
      </div>
    </div>`;
}

async function openDispute(deductionId) {
  const r = await api(`/api/deductions/${deductionId}/dispute`, { method: 'POST' });
  location.hash = `#/dispute/${r.id}`;
}
window.openDispute = openDispute;

async function deductions() {
  const q = state.kind ? `?kind=${state.kind}` : '';
  const d = await api('/api/deductions' + q);
  const kinds = ['', 'error_charge', 'refund', 'adjustment', 'variance'];
  view.innerHTML = `
    <div class="eyebrow">Deductions</div>
    <h1>Line by line</h1>
    <p class="sub">Every deduction the platforms reported, with the order arithmetic beside it. Contestable rows can be turned into a dispute packet in one click.</p>
    <div class="chips">${kinds.map(k => `<button class="chip ${state.kind === k ? 'on' : ''}" data-k="${k}">${k || 'all'}</button>`).join('')}</div>
    <div class="panel" style="padding:0"><table>
      <thead><tr><th>Date</th><th>Order</th><th>Store</th><th>Type</th><th>Customer</th><th class="num">Subtotal</th><th class="num">Payout</th><th class="num">Amount</th><th>Status</th><th></th></tr></thead>
      <tbody>${d.deductions.map(r => `<tr>
        <td class="mono">${esc(date(r.placed_at))}</td>
        <td class="mono">${esc(r.order_id)}</td>
        <td>${esc(r.store)}<div class="meta">${esc(r.platform)}</div></td>
        <td><span class="tag">${esc(r.type)}</span></td>
        <td>${esc(r.customer || '—')}</td>
        <td class="num">${money(r.subtotal)}</td>
        <td class="num">${money(r.net_payout)}</td>
        <td class="num">${money(r.amount)}</td>
        <td>${r.dispute_status ? esc(r.dispute_status) : (r.contestable ? 'open' : 'expected')}</td>
        <td>${r.contestable ? (r.dispute_id ? `<a href="#/dispute/${r.dispute_id}">packet</a>` : `<button class="btn" onclick="openDispute(${r.id})">dispute</button>`) : ''}</td>
      </tr>`).join('')}</tbody></table></div>`;
  document.querySelectorAll('[data-k]').forEach(b => b.onclick = () => { state.kind = b.dataset.k; deductions(); });
}

async function claimants() {
  const d = await api('/api/claimants');
  view.innerHTML = `
    <div class="eyebrow">Repeat claimants</div>
    <h1>The same diner, the same claim</h1>
    <p class="sub">Households that have filed three or more contestable claims, with the money and the date span. This is the argument the platform's appeal form does not ask for and does not expect.</p>
    <div class="panel" style="padding:0"><table>
      <thead><tr><th>Customer</th><th>Address</th><th class="num">Orders</th><th class="num">Claims</th><th class="num">Value</th><th>First seen</th><th>Last seen</th><th>Pattern</th></tr></thead>
      <tbody>${d.claimants.map(c => `<tr>
        <td class="t">${esc(c.customer)}</td><td>${esc(c.address)}</td>
        <td class="num">${c.orders}</td><td class="num">${c.claims}</td><td class="num">${money(c.contested_value)}</td>
        <td class="mono">${esc(date(c.first_seen))}</td><td class="mono">${esc(date(c.last_seen))}</td>
        <td><span class="tag">${esc(c.pattern)}</span></td></tr>`).join('') || '<tr><td colspan="8" class="empty">No repeat claimants in this window.</td></tr>'}</tbody></table></div>`;
}

async function disputes() {
  const d = await api(`/api/disputes?status=${state.disputeStatus}`);
  view.innerHTML = `
    <div class="eyebrow">Disputes</div>
    <h1>Filed, waiting, won</h1>
    <p class="sub">Each packet carries the order arithmetic, the claimant history and the evidence checklist the platform's appeal flow now demands. Status and recovery are tracked per dispute.</p>
    <div class="chips">${['all','draft','filed','won','lost','withdrawn'].map(s => `<button class="chip ${state.disputeStatus === s ? 'on' : ''}" data-s="${s}">${s}</button>`).join('')}</div>
    <div class="panel" style="padding:0"><table>
      <thead><tr><th>Opened</th><th>Store</th><th>Order</th><th>Type</th><th class="num">Claimed</th><th>Deadline</th><th>Status</th><th class="num">Recovered</th></tr></thead>
      <tbody>${d.disputes.map(x => `<tr onclick="location.hash='#/dispute/${x.id}'" style="cursor:pointer">
        <td class="mono">${esc(date(x.created_at))}</td>
        <td>${esc(x.store)}<div class="meta">${esc(x.platform)}</div></td>
        <td class="mono">${esc(x.order_id)}</td>
        <td><span class="tag">${esc(x.type)}</span></td>
        <td class="num">${money(Math.abs(x.amount))}</td>
        <td class="mono">${esc(x.deadline)}</td>
        <td>${esc(x.status)}</td>
        <td class="num">${money(x.recovered_amount)}</td></tr>`).join('') || '<tr><td colspan="8" class="empty">No disputes yet — build one from a deduction.</td></tr>'}</tbody></table></div>`;
  document.querySelectorAll('[data-s]').forEach(b => b.onclick = () => { state.disputeStatus = b.dataset.s; disputes(); });
}

async function dispute(id) {
  const d = await api(`/api/disputes/${id}`);
  view.innerHTML = `
    <div class="crumbs"><a href="#/disputes">Disputes</a> / packet ${d.id}</div>
    <div class="row" style="align-items:flex-start">
      <div style="flex:1"><h1>${esc(d.store)} · order ${esc(d.platform_order)}</h1>
      <div class="row" style="margin-top:6px"><span class="tag">${esc(d.type)}</span><span class="tag">${esc(d.status)}</span><span class="mono">${money(Math.abs(d.amount))}</span><span class="mono">deadline ${esc(d.deadline)}</span></div></div>
      <a class="btn" href="/api/disputes/${d.id}/packet" target="_blank">Open packet text</a>
    </div>
    ${d.status !== 'won' && d.status !== 'lost' ? `<div class="panel" style="margin-top:16px"><h3>Mark outcome</h3>
      <div class="row">
        <input type="text" id="rec" placeholder="Recovered amount" value="${Math.abs(d.amount).toFixed(2)}" style="width:160px">
        <button class="btn primary" onclick="decide(${d.id},'filed')">Mark filed</button>
        <button class="btn" onclick="decide(${d.id},'won')">Won</button>
        <button class="btn" onclick="decide(${d.id},'lost')">Lost</button>
        <button class="btn ghost" onclick="decide(${d.id},'withdrawn')">Withdraw</button>
      </div></div>` : `<div class="notice">Outcome: ${esc(d.status)} · recovered ${money(d.recovered_amount)}</div>`}
    <div class="grid2">
      <div class="panel"><h3>The packet</h3><div class="packet">${esc(d.packet)}</div></div>
      <div>
        <div class="panel"><h3>Claim</h3><p style="font-size:13.5px">${esc(d.claim)}</p></div>
        <div class="panel"><h3>Evidence checklist</h3>${d.evidence.map(e => `<div class="row" style="padding:5px 0;border-bottom:1px solid var(--rule)"><input type="checkbox"> <span style="font-size:13px">${esc(e)}</span></div>`).join('')}</div>
      </div>
    </div>`;
}

async function decide(id, status) {
  const rec = document.getElementById('rec');
  await api(`/api/disputes/${id}/decide`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status, recovered: status === 'won' ? Number(rec ? rec.value : 0) : 0 }),
  });
  dispute(id);
}
window.decide = decide;

window.addEventListener('hashchange', route);
route();
