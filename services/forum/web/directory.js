/* CFP+ read-only directory: no invented IDs, roles or public routes. */
(function () {
  'use strict';
  var root = document.querySelector('[data-directory-root]');
  if (!root) return;
  function el(tag, text, attrs) {
    var n = document.createElement(tag);
    if (text) n.textContent = text;
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    return n;
  }
  function api(path) {
    return fetch(path, { credentials: 'same-origin', headers: { Accept: 'application/json' } }).then(function (r) {
      if (!r.ok) throw new Error('Không tải được dữ liệu (' + r.status + ').');
      return r.json();
    });
  }
  // HG 20/12/2026 mục 2: Render là Website Sandbox chính. Ưu tiên đường dẫn Sandbox /{ID}/ (API chỉ trả khi trang có
  // thật trên Sandbox); địa chỉ chính thức https://cfp.plus/{ID}/ giữ ở title. Chỉ nhận đúng hai dạng này.
  function idHref(sb, canon) {
    if (/^\/([0-9]{1,32}\/)?$/.test(sb || '')) return sb;
    return /^https:\/\/cfp\.plus\/([0-9]{1,32}\/)?$/.test(canon || '') ? canon : null;
  }
  function section(title) { var s = el('section', '', { 'class': 'section' }); s.appendChild(el('h2', title)); root.appendChild(s); return s; }
  function render(h, d, hs) {
    root.replaceChildren();
    root.appendChild(el('p', h.status, { 'role': 'status' }));
    var taxonomy = section('5 Nhóm • 10 Chương');
    taxonomy.appendChild(el('p', h.groups.map(function (g) { return g.name; }).join(' • ')));
    var chapters = el('ul');
    h.chapters.forEach(function (c) { var li = el('li'); li.appendChild(el('a', 'Chương ' + c.id + ' • ' + c.name, { href: idHref(c.sandbox_link, c.link) || '#', title: 'Bản chính thức: ' + c.link, 'data-testid': 'directory-chapter' })); chapters.appendChild(li); });
    taxonomy.appendChild(chapters);
    var offices = section('Văn Phòng • Link riêng cố định');
    offices.appendChild(el('label', 'Tìm theo tên hoặc ID Registry', { 'for': 'office-search' }));
    var input = el('input', '', { id: 'office-search', type: 'search', autocomplete: 'off', 'aria-controls': 'office-list' });
    offices.appendChild(input);
    var count = el('p', '', { 'role': 'status', 'aria-live': 'polite', 'data-testid': 'directory-count' }); offices.appendChild(count);
    var list = el('ul', '', { id: 'office-list', 'class': 'office-grid' }); offices.appendChild(list);
    function filter() {
      var q = input.value.trim().toLocaleLowerCase('vi');
      var found = h.offices.filter(function (o) { return (o.name + ' ' + o.canonical_id).toLocaleLowerCase('vi').includes(q); });
      list.replaceChildren();
      found.forEach(function (o) {
        var li = el('li', '', { 'class': 'chapter-card' });
        // Derive only a technical route from an existing API office ID, never accept arbitrary hrefs.
        if (!/^[0-9]{1,32}$/.test(o.canonical_id)) return;
        li.appendChild(el('a', o.name + ' • ' + o.canonical_id, { href: '/_internal/office/' + o.canonical_id + '/', 'data-testid': 'directory-office' }));
        li.appendChild(el('p', 'Xác minh: ' + o.verification)); list.appendChild(li);
      });
      count.textContent = found.length ? found.length + ' Văn Phòng' : 'Chưa có Văn Phòng phù hợp.';
    }
    input.addEventListener('input', filter); filter();
    if (hs) {  // HG 20/12/2026 mục 5: đủ điều kiện làm chủ nhà ≠ đã mở Văn Phòng ≠ SBT đã kích hoạt
      var hostSec = section('ID đủ điều kiện làm chủ nhà • danh mục Backend');
      hostSec.appendChild(el('p', hs.eligible + ' ID đủ điều kiện • ' + hs.with_office + ' đã mở Văn Phòng • ' + hs.note,
        { 'data-testid': 'hosts-count' }));
      var det = el('details'); det.appendChild(el('summary', 'Chưa mở Văn Phòng (' + (hs.eligible - hs.with_office) + ')'));
      var hl = el('ul', '', { 'class': 'office-grid' });
      hs.hosts.forEach(function (x) {
        if (x.office || !/^[0-9]{1,32}$/.test(x.id)) return;
        var li = el('li', '', { 'data-testid': 'host-pending' });
        var href = idHref(x.sandbox_link, null);
        li.appendChild(href ? el('a', x.id + (x.name ? ' • ' + x.name : ''), { href: href, title: 'Bản chính thức: ' + x.link })
                            : el('span', x.id + (x.name ? ' • ' + x.name : '') + ' • chưa có trang'));
        hl.appendChild(li);
      });
      det.appendChild(hl); hostSec.appendChild(det);
    }
    var countries = section('Danh bạ quốc gia • Registry chỉ đọc');
    var countryList = el('ul');
    d.countries.forEach(function (c) {
      var li = el('li');
      li.appendChild(el('a', c.name + ' • ' + c.country_id, { href: idHref(c.sandbox_link, c.link) || '#', title: 'Bản chính thức: ' + c.link, 'data-testid': 'directory-country' }));
      li.appendChild(el('span', ' • ' + c.coverage + ' • ' + c.developers + ' nhà phát triển'));
      countryList.appendChild(li);
    }); countries.appendChild(countryList);
    var modules = section('Trạng thái module • Theo API sandbox');
    var ml = el('ul'); h.modules.forEach(function (m) { ml.appendChild(el('li', m.name + ' • ' + m.status + (m.note ? ' • ' + m.note : ''))); }); modules.appendChild(ml);
    root.setAttribute('data-ready', '1'); root.setAttribute('aria-busy', 'false');
  }
  function load() {
    Promise.all([api('/api/hub/69'), api('/api/directory/countries'),
      api('/api/office/hosts').catch(function () { return null; })]).then(function (r) { render(r[0], r[1], r[2]); }).catch(function (e) {
      root.replaceChildren(el('p', e.message, { role: 'alert' }));
      var retry = el('button', 'Thử lại', { type: 'button' }); retry.addEventListener('click', load); root.appendChild(retry);
      root.setAttribute('aria-busy', 'false');
    });
  }
  load();
})();
