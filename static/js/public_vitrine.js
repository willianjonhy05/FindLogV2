document.addEventListener('DOMContentLoaded', () => {
  const grid = document.getElementById('vitrineGrid');
  const sentinel = document.getElementById('vitrineSentinel');
  if (!grid || !sentinel) return;

  const vitrineUrl = grid.dataset.vitrineUrl || window.location.pathname;
  let hasNext = grid.dataset.hasNext === 'true';
  let nextPage = grid.dataset.nextPage ? Number(grid.dataset.nextPage) : null;
  let isLoading = false;
  const instCnpj = grid.dataset.instCnpj || '';
  const isUsuario = grid.dataset.isUsuario === 'true';
  const loginUrl = grid.dataset.loginUrl || '/login/';

  const searchInput = document.getElementById('vitrineBusca');
  const predioSelect = document.getElementById('vitrinePredio');
  const categoriaSelect = document.getElementById('vitrineCategoria');
  const ordemInput = document.getElementById('vitrineOrdem');

  function isSafeUrl(url) {
    if (!url || typeof url !== 'string') return false;
    const trimmed = url.trim();
    return trimmed.startsWith('/') || trimmed.startsWith('http://') || trimmed.startsWith('https://');
  }

  function createIcon(cls) {
    const i = document.createElement('i');
    i.className = cls;
    i.setAttribute('aria-hidden', 'true');
    return i;
  }

  function buildCard(item) {
    const col = document.createElement('div');
    col.className = 'col-12 col-sm-6 col-lg-4';

    const article = document.createElement('article');
    article.className = 'vitrine-card';

    const media = document.createElement('div');
    media.className = 'vitrine-media';

    if (item.contem_dados_sensiveis) {
      const lgpdBox = document.createElement('div');
      lgpdBox.className = 'vitrine-lgpd-placeholder';
      lgpdBox.appendChild(createIcon('bi bi-shield-lock-fill fs-1 text-warning mb-2'));
      const strong = document.createElement('strong');
      strong.className = 'small';
      strong.textContent = 'Documento / Cartão Protegido (LGPD)';
      const sub = document.createElement('span');
      sub.className = 'text-white-50';
      sub.style.fontSize = '0.78rem';
      sub.textContent = 'Foto ocultada para proteção de dados pessoais';
      lgpdBox.appendChild(strong);
      lgpdBox.appendChild(sub);
      media.appendChild(lgpdBox);
    } else if (isSafeUrl(item.thumbnail_url)) {
      const img = document.createElement('img');
      img.src = item.thumbnail_url;
      img.alt = `Foto de ${item.nome || 'item encontrado'}`;
      img.loading = 'lazy';
      img.decoding = 'async';
      media.appendChild(img);
    } else {
      const noPhoto = document.createElement('div');
      noPhoto.className = 'text-center text-muted p-3';
      noPhoto.appendChild(createIcon('bi bi-image fs-1 d-block mb-1'));
      const txt = document.createElement('span');
      txt.className = 'small';
      txt.textContent = 'Sem fotografia';
      noPhoto.appendChild(txt);
      media.appendChild(noPhoto);
    }

    const body = document.createElement('div');
    body.className = 'p-3 p-md-4 d-flex flex-column flex-grow-1';

    const topRow = document.createElement('div');
    topRow.className = 'd-flex justify-content-between align-items-center mb-2 gap-2';
    const catBadge = document.createElement('span');
    catBadge.className = 'badge bg-light text-secondary border';
    catBadge.appendChild(createIcon('bi bi-tag-fill me-1'));
    catBadge.appendChild(document.createTextNode(item.categoria || 'Sem categoria'));

    const codeSpan = document.createElement('span');
    codeSpan.className = 'small text-muted font-monospace';
    codeSpan.textContent = `#${item.codigo || ''}`;
    topRow.appendChild(catBadge);
    topRow.appendChild(codeSpan);

    const title = document.createElement('h2');
    title.className = 'h6 fw-bold text-dark mb-2';
    title.textContent = item.nome || 'Item sem identificação';

    body.appendChild(topRow);
    body.appendChild(title);

    if (item.descricao) {
      const desc = document.createElement('p');
      desc.className = 'small text-secondary mb-3 flex-grow-1';
      desc.textContent = item.descricao.length > 140 ? `${item.descricao.slice(0, 137)}...` : item.descricao;
      body.appendChild(desc);
    } else {
      const spacer = document.createElement('div');
      spacer.className = 'flex-grow-1';
      body.appendChild(spacer);
    }

    const meta = document.createElement('div');
    meta.className = 'small text-muted mb-3';

    const locLine = document.createElement('div');
    locLine.appendChild(createIcon('bi bi-geo-alt-fill text-primary me-1'));
    locLine.appendChild(
      document.createTextNode(
        item.predio ? `Prédio ${item.predio} • ${item.local || ''}` : (item.local || 'Local não informado')
      )
    );

    const dateLine = document.createElement('div');
    dateLine.appendChild(createIcon('bi bi-calendar3 text-secondary me-1'));
    dateLine.appendChild(document.createTextNode(`Encontrado em ${item.data_encontrado_fmt || ''}`));

    meta.appendChild(locLine);
    meta.appendChild(dateLine);
    body.appendChild(meta);

    const claimPath = `/findlog/abrir-reivindicacao/${encodeURIComponent(item.uuid || '')}/`;
    const btn = document.createElement('a');
    btn.className = 'btn vitrine-btn-claim w-100';
    btn.href = isUsuario
      ? claimPath
      : `${loginUrl}?next=${encodeURIComponent(claimPath)}&inst=${encodeURIComponent(instCnpj)}`;
    btn.appendChild(createIcon('bi bi-person-raised-hand me-1'));
    btn.appendChild(document.createTextNode('Este item é meu'));
    body.appendChild(btn);

    article.appendChild(media);
    article.appendChild(body);
    col.appendChild(article);
    return col;
  }

  async function loadNextPage() {
    if (!hasNext || !nextPage || isLoading) return;
    isLoading = true;
    sentinel.classList.remove('d-none');

    const params = new URLSearchParams();
    params.set('format', 'json');
    params.set('page', String(nextPage));
    if (searchInput && searchInput.value.trim()) params.set('q', searchInput.value.trim());
    if (predioSelect && predioSelect.value) params.set('predio', predioSelect.value);
    if (categoriaSelect && categoriaSelect.value) params.set('categoria', categoriaSelect.value);
    if (ordemInput && ordemInput.value) params.set('ordem', ordemInput.value);

    try {
      const resp = await fetch(`${vitrineUrl}?${params.toString()}`, {
        headers: { 'X-Requested-With': 'XMLHttpRequest' },
      });
      if (!resp.ok) throw new Error('Erro ao carregar vitrine');
      const data = await resp.json();
      const fragment = document.createDocumentFragment();
      (data.itens || []).forEach((item) => fragment.appendChild(buildCard(item)));
      grid.appendChild(fragment);
      hasNext = Boolean(data.has_next);
      nextPage = data.next_page || null;
    } catch (e) {
      hasNext = false;
    } finally {
      isLoading = false;
      sentinel.classList.toggle('d-none', !hasNext);
    }
  }

  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver((entries) => {
      if (entries[0].isIntersecting && hasNext && nextPage && !isLoading) {
        loadNextPage();
      }
    }, { rootMargin: '250px 0px' });
    observer.observe(sentinel);
  }
});
