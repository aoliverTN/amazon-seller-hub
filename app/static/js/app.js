/* ── API helper ──────────────────────────────────────── */
async function api(path, method = 'GET', body = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body) opts.body = JSON.stringify(body);
  const resp = await fetch(`/api${path}`, opts);
  if (!resp.ok) {
    const err = await resp.text();
    throw new Error(err || `HTTP ${resp.status}`);
  }
  return resp.json();
}

/* ── Toast ───────────────────────────────────────────── */
let toastTimer;
function toast(msg, type = 'default') {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = `show ${type}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.className = '', 3000);
}

/* ── Tab routing ─────────────────────────────────────── */
function showPage(name) {
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('nav button').forEach(b => b.classList.remove('active'));
  document.getElementById(`page-${name}`).classList.add('active');
  document.querySelector(`[data-page="${name}"]`).classList.add('active');
  if (name === 'dashboard') loadDashboard();
  if (name === 'deals') loadDeals();
  if (name === 'listings') loadListings();
  if (name === 'settings') loadSettings();
}

/* ── Dashboard ───────────────────────────────────────── */
async function loadDashboard() {
  try {
    const data = await api('/dashboard/stats');
    document.getElementById('stat-total-deals').textContent = data.deals.total;
    document.getElementById('stat-new-deals').textContent = data.deals.new;
    document.getElementById('stat-starred').textContent = data.deals.starred;
    document.getElementById('stat-listings').textContent = data.listings.total;

    // Config status
    updateConfigBadge(data.config);

    // Last scan
    const scanEl = document.getElementById('last-scan');
    if (data.last_scan) {
      const ts = new Date(data.last_scan.started_at).toLocaleString();
      scanEl.textContent = `Last scan: ${data.last_scan.retailer} — ${data.last_scan.items_scanned} items, ${data.last_scan.deals_found} deals (${ts})`;
    } else {
      scanEl.textContent = 'No scans yet. Click "Scan Now" to start.';
    }

    // Top deals
    const tbody = document.getElementById('top-deals-tbody');
    tbody.innerHTML = '';
    (data.top_deals || []).forEach(deal => {
      tbody.innerHTML += renderDealRow(deal);
    });
  } catch (e) {
    console.error('Dashboard load error:', e);
  }
}

function updateConfigBadge(config) {
  const paEl = document.getElementById('badge-pa-api');
  const spEl = document.getElementById('badge-sp-api');
  if (paEl) {
    paEl.className = `status-badge ${config.pa_api_configured ? 'configured' : 'unconfigured'}`;
    paEl.textContent = config.pa_api_configured ? 'PA-API ✓' : 'PA-API not set';
  }
  if (spEl) {
    spEl.className = `status-badge ${config.sp_api_configured ? 'configured' : 'unconfigured'}`;
    spEl.textContent = config.sp_api_configured ? 'SP-API ✓' : 'SP-API not set';
  }
}

/* ── Deals ───────────────────────────────────────────── */
let currentDeals = [];

async function loadDeals() {
  const retailer = document.getElementById('filter-retailer').value;
  const minMargin = document.getElementById('filter-margin').value;
  const minScore = document.getElementById('filter-score').value;
  const status = document.getElementById('filter-status').value;
  const starred = document.getElementById('filter-starred').value;

  let url = '/arbitrage/deals?limit=100';
  if (retailer) url += `&retailer=${retailer}`;
  if (minMargin) url += `&min_margin=${parseFloat(minMargin) / 100}`;
  if (minScore) url += `&min_score=${minScore}`;
  if (status) url += `&status=${status}`;
  if (starred === 'true') url += `&starred=true`;

  try {
    const data = await api(url);
    currentDeals = data.deals || [];
    const tbody = document.getElementById('deals-tbody');
    tbody.innerHTML = '';
    if (!currentDeals.length) {
      tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;padding:40px;color:#888;">No deals found. Try scanning or adjusting filters.</td></tr>`;
      document.getElementById('deals-count').textContent = '0 deals';
      return;
    }
    currentDeals.forEach(deal => {
      tbody.innerHTML += renderDealRow(deal);
    });
    document.getElementById('deals-count').textContent = `${data.total} deals`;
  } catch (e) {
    toast('Failed to load deals: ' + e.message, 'error');
  }
}

function renderDealRow(deal) {
  const margin = deal.margin_pct != null ? (deal.margin_pct * 100).toFixed(1) : null;
  const marginClass = margin == null ? 'unknown' : margin >= 30 ? 'high' : margin >= 20 ? 'medium' : 'low';
  const marginText = margin != null ? `${margin}%` : '—';

  const score = deal.ai_score ?? 50;
  const scoreColor = score >= 70 ? '#067D62' : score >= 40 ? '#f57f17' : '#B12704';

  const imgSrc = deal.retailer_image_url || 'https://via.placeholder.com/48';

  return `
  <tr onclick="openDealDetail(${deal.id})" style="cursor:pointer">
    <td><img src="${escHtml(imgSrc)}" class="deal-image" loading="lazy" onerror="this.src='https://via.placeholder.com/48'"></td>
    <td>
      <div style="max-width:220px">
        <div style="font-weight:600;font-size:13px;line-height:1.3">${escHtml(deal.product_name)}</div>
        ${deal.category ? `<div style="font-size:11px;color:#888;margin-top:2px">${escHtml(deal.category)}</div>` : ''}
      </div>
    </td>
    <td><span class="retailer-badge ${deal.retailer}">${deal.retailer.replace('_', ' ')}</span></td>
    <td style="font-weight:700">$${(deal.retailer_sale_price || 0).toFixed(2)}</td>
    <td>${deal.amazon_current_price ? `$${deal.amazon_current_price.toFixed(2)}` : '<span style="color:#888">—</span>'}</td>
    <td><span class="margin-chip ${marginClass}">${marginText}</span></td>
    <td>
      <div class="score-bar-wrap">
        <div class="score-bar"><div class="score-bar-fill" style="width:${score}%;background:${scoreColor}"></div></div>
        <span class="score-label" style="color:${scoreColor}">${score}</span>
      </div>
    </td>
    <td>
      <select class="status-select" onchange="updateDealStatus(${deal.id}, this.value)" onclick="event.stopPropagation()">
        ${['new','saved','purchased','listed','archived'].map(s =>
          `<option value="${s}" ${s === deal.status ? 'selected' : ''}>${s}</option>`
        ).join('')}
      </select>
    </td>
    <td>
      <button class="star-btn ${deal.is_starred ? 'starred' : ''}" onclick="event.stopPropagation(); toggleStar(${deal.id}, this)">★</button>
    </td>
  </tr>`;
}

async function openDealDetail(dealId) {
  const deal = currentDeals.find(d => d.id === dealId);
  if (!deal) return;

  const panel = document.getElementById('deal-detail-panel');
  panel.innerHTML = `
    <button class="close-btn" onclick="document.getElementById('deal-detail-panel').classList.remove('open')">✕</button>
    <h3>${escHtml(deal.product_name)}</h3>
    ${deal.retailer_image_url ? `<img src="${escHtml(deal.retailer_image_url)}" style="width:100%;max-height:200px;object-fit:contain;border-radius:8px;background:#f5f5f5;margin-bottom:12px">` : ''}

    <div class="detail-row"><span class="key">Retailer</span><span class="val">${deal.retailer.replace('_',' ')}</span></div>
    <div class="detail-row"><span class="key">Buy Price</span><span class="val" style="color:#067D62">$${(deal.retailer_sale_price||0).toFixed(2)}</span></div>
    ${deal.retailer_original_price ? `<div class="detail-row"><span class="key">Original Price</span><span class="val" style="text-decoration:line-through;color:#888">$${deal.retailer_original_price.toFixed(2)}</span></div>` : ''}
    <div class="detail-row"><span class="key">Amazon Price</span><span class="val">${deal.amazon_current_price ? `$${deal.amazon_current_price.toFixed(2)}` : 'N/A'}</span></div>
    <div class="detail-row"><span class="key">Gross Profit</span><span class="val" style="color:${(deal.gross_profit||0)>0?'#067D62':'#B12704'}">${deal.gross_profit ? `$${deal.gross_profit.toFixed(2)}` : 'N/A'}</span></div>
    <div class="detail-row"><span class="key">Margin</span><span class="val">${deal.margin_pct_display || 'N/A'}</span></div>
    <div class="detail-row"><span class="key">Est. FBA Fees</span><span class="val">${deal.estimated_fba_fees ? `$${deal.estimated_fba_fees.toFixed(2)}` : 'N/A'}</span></div>
    <div class="detail-row"><span class="key">Est. Referral Fee</span><span class="val">${deal.estimated_referral_fee ? `$${deal.estimated_referral_fee.toFixed(2)}` : 'N/A'}</span></div>
    <div class="detail-row"><span class="key">Sales Rank</span><span class="val">${deal.amazon_sales_rank ? `#${deal.amazon_sales_rank.toLocaleString()}` : 'N/A'}</span></div>
    <div class="detail-row"><span class="key">Reviews</span><span class="val">${deal.amazon_review_count ? `${deal.amazon_review_count} (${deal.amazon_rating}★)` : 'N/A'}</span></div>
    <div class="detail-row"><span class="key">AI Score</span><span class="val">${deal.ai_score ?? 'N/A'}/100</span></div>
    ${deal.ai_analysis ? `<div style="background:#f9f9f9;border-radius:8px;padding:12px;margin-top:8px;font-size:13px;line-height:1.5">${escHtml(deal.ai_analysis)}</div>` : ''}
    ${deal.ai_risks && JSON.parse(deal.ai_risks || '[]').length ? `
      <div style="margin-top:8px">
        <div style="font-size:12px;font-weight:600;color:#B12704;margin-bottom:4px">RISKS</div>
        <ul class="risks-list">${JSON.parse(deal.ai_risks).map(r => `<li>${escHtml(r)}</li>`).join('')}</ul>
      </div>` : ''}

    <div style="display:flex;gap:8px;margin-top:16px;flex-wrap:wrap">
      <a href="${escHtml(deal.retailer_url)}" target="_blank" class="btn btn-secondary btn-sm">View on ${deal.retailer.replace('_',' ')}</a>
      ${deal.amazon_url ? `<a href="${escHtml(deal.amazon_url)}" target="_blank" class="btn btn-secondary btn-sm">View on Amazon</a>` : ''}
      ${deal.amazon_asin ? `<button class="btn btn-primary btn-sm" onclick="createListingFromDeal(${deal.id}, '${deal.amazon_asin}', ${deal.retailer_sale_price})">Create Listing</button>` : ''}
    </div>
  `;
  panel.classList.add('open');
}

async function toggleStar(dealId, btn) {
  try {
    const res = await api(`/arbitrage/deals/${dealId}/star`, 'PUT');
    btn.classList.toggle('starred', res.is_starred);
    // Update local cache
    const deal = currentDeals.find(d => d.id === dealId);
    if (deal) deal.is_starred = res.is_starred;
  } catch (e) {
    toast('Failed to update: ' + e.message, 'error');
  }
}

async function updateDealStatus(dealId, status) {
  try {
    await api(`/arbitrage/deals/${dealId}/status`, 'PUT', { status });
    toast(`Status updated to ${status}`, 'success');
  } catch (e) {
    toast('Failed to update status: ' + e.message, 'error');
  }
}

async function triggerScan(retailer = 'all') {
  const btn = document.getElementById('scan-btn');
  const indicator = document.getElementById('scan-indicator');
  btn.disabled = true;
  indicator.style.display = 'inline-flex';
  toast(`Starting ${retailer} scan...`);

  try {
    await api(`/arbitrage/scan?retailer=${retailer}`);
    toast('Scan started in background. Deals will appear shortly.', 'success');
    // Poll for completion
    setTimeout(() => {
      loadDeals();
      indicator.style.display = 'none';
      btn.disabled = false;
    }, 15000);
  } catch (e) {
    toast('Scan failed: ' + e.message, 'error');
    btn.disabled = false;
    indicator.style.display = 'none';
  }
}

/* ── Listings ─────────────────────────────────────────── */
async function loadListings() {
  const status = document.getElementById('filter-listing-status')?.value || '';
  let url = '/listings/?limit=100';
  if (status) url += `&status=${status}`;

  try {
    const listings = await api(url);
    const grid = document.getElementById('listings-grid');
    if (!listings.length) {
      grid.innerHTML = `
        <div class="empty-state" style="grid-column:1/-1">
          <h3>No listings yet</h3>
          <p>Create a listing from a deal or enter an ASIN manually.</p>
          <button class="btn btn-primary" onclick="openNewListingModal()">+ New Listing</button>
        </div>`;
      return;
    }
    grid.innerHTML = listings.map(renderListingCard).join('');
  } catch (e) {
    toast('Failed to load listings: ' + e.message, 'error');
  }
}

function renderListingCard(listing) {
  return `
  <div class="listing-card">
    <div class="asin">ASIN: ${escHtml(listing.amazon_asin)}</div>
    <div class="listing-title">${escHtml(listing.title || '(no title — generate content)')}</div>
    <div class="listing-meta">
      <span class="status-pill ${listing.status}">${listing.status}</span>
      ${listing.price ? `<span style="font-weight:700">$${listing.price.toFixed(2)}</span>` : ''}
      <span style="color:#888;font-size:12px">${listing.condition}</span>
      <span style="color:#888;font-size:12px">Qty: ${listing.quantity}</span>
    </div>
    ${listing.error_message ? `<div style="font-size:12px;color:#B12704;background:#fce4e4;padding:6px 8px;border-radius:4px">${escHtml(listing.error_message)}</div>` : ''}
    <div class="listing-actions">
      ${!listing.title ? `<button class="btn btn-primary btn-sm" onclick="generateListingContent(${listing.id})">Generate Content</button>` : ''}
      ${listing.title && listing.status === 'draft' ? `<button class="btn btn-success btn-sm" onclick="submitListing(${listing.id})">Submit to Amazon</button>` : ''}
      ${listing.status === 'draft' || listing.status === 'error' ? `<button class="btn btn-secondary btn-sm" onclick="editListing(${listing.id})">Edit</button>` : ''}
      ${listing.status === 'draft' ? `<button class="btn btn-danger btn-sm" onclick="deleteListing(${listing.id})">Delete</button>` : ''}
    </div>
  </div>`;
}

async function generateListingContent(listingId) {
  toast('Generating content with Claude AI...');
  try {
    await api(`/listings/${listingId}/generate-content`, 'POST');
    toast('Content generated!', 'success');
    loadListings();
  } catch (e) {
    toast('Generation failed: ' + e.message, 'error');
  }
}

async function submitListing(listingId) {
  if (!confirm('Submit this listing to Amazon? Make sure your SP-API credentials are configured.')) return;
  try {
    const result = await api(`/listings/${listingId}/submit`, 'POST');
    if (result.status === 'submitted') {
      toast('Listing submitted to Amazon!', 'success');
    } else {
      toast('Submission error: ' + (result.error_message || 'Unknown error'), 'error');
    }
    loadListings();
  } catch (e) {
    toast('Submit failed: ' + e.message, 'error');
  }
}

async function deleteListing(listingId) {
  if (!confirm('Delete this listing draft?')) return;
  try {
    await api(`/listings/${listingId}`, 'DELETE');
    toast('Listing deleted', 'success');
    loadListings();
  } catch (e) {
    toast('Delete failed: ' + e.message, 'error');
  }
}

async function createListingFromDeal(dealId, asin, buyPrice) {
  document.getElementById('new-listing-asin').value = asin;
  document.getElementById('new-listing-price').value = '';
  document.getElementById('new-listing-deal-id').value = dealId;
  document.getElementById('new-listing-modal').classList.add('open');
  toast(`Creating listing for ASIN ${asin}`);
  // Close detail panel
  document.getElementById('deal-detail-panel').classList.remove('open');
  showPage('listings');
}

function openNewListingModal() {
  document.getElementById('new-listing-asin').value = '';
  document.getElementById('new-listing-price').value = '';
  document.getElementById('new-listing-deal-id').value = '';
  document.getElementById('new-listing-modal').classList.add('open');
}

async function submitNewListing() {
  const asin = document.getElementById('new-listing-asin').value.trim();
  const price = parseFloat(document.getElementById('new-listing-price').value);
  const condition = document.getElementById('new-listing-condition').value;
  const quantity = parseInt(document.getElementById('new-listing-qty').value) || 1;
  const dealId = document.getElementById('new-listing-deal-id').value;

  if (!asin || !price) {
    toast('ASIN and price are required', 'error');
    return;
  }

  try {
    const body = { amazon_asin: asin, price, condition, quantity };
    if (dealId) body.deal_id = parseInt(dealId);
    const listing = await api('/listings/', 'POST', body);
    toast('Listing draft created!', 'success');
    document.getElementById('new-listing-modal').classList.remove('open');
    loadListings();
  } catch (e) {
    toast('Failed to create listing: ' + e.message, 'error');
  }
}

/* ── Settings ─────────────────────────────────────────── */
async function loadSettings() {
  try {
    const data = await api('/dashboard/stats');
    const cfg = data.config;
    document.getElementById('setting-pa-status').textContent = cfg.pa_api_configured
      ? '✓ Configured' : '✗ Not configured';
    document.getElementById('setting-sp-status').textContent = cfg.sp_api_configured
      ? '✓ Configured' : '✗ Not configured';
    document.getElementById('setting-margin').value = Math.round(cfg.min_margin_threshold * 100);
    document.getElementById('setting-scheduler').textContent = data.scheduler.running ? 'Running' : 'Stopped';
    const jobs = data.scheduler.jobs || [];
    const scanJob = jobs.find(j => j.id === 'arbitrage_scan');
    if (scanJob && scanJob.next_run) {
      document.getElementById('setting-next-scan').textContent = new Date(scanJob.next_run).toLocaleString();
    }
  } catch (e) {
    console.error('Settings load error:', e);
  }
}

/* ── Utility ──────────────────────────────────────────── */
function escHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function editListing(id) {
  toast('Edit modal coming soon — use the API directly for now.');
}

/* ── Init ─────────────────────────────────────────────── */
document.addEventListener('DOMContentLoaded', () => {
  showPage('dashboard');

  // Filter change listeners
  ['filter-retailer','filter-margin','filter-score','filter-status','filter-starred'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('change', loadDeals);
  });
  const filterListing = document.getElementById('filter-listing-status');
  if (filterListing) filterListing.addEventListener('change', loadListings);
});
