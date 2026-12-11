/* ==========================================================================
   FINDLOG — FEED DO USUÁRIO (usuario/feed.html)
   --------------------------------------------------------------------------
   Busca com debounce, ordenação, filtro por categoria e paginação infinita
   consumindo ?format=json do próprio feed. Todo o DOM é montado com a API
   de elementos (FindLog.el) — nenhum HTML é interpolado a partir de dados.
   Depende de app.js (FindLog.el, FindLog.icon, FindLog.toast, FindLog.copy).
   ========================================================================== */
(function () {
  'use strict';

  function initFeed() {
    const FindLog = window.FindLog;
    const feed = document.getElementById('feedGrid');
    if (!feed || !FindLog || !FindLog.el) return;

    const { el } = FindLog;
    const icon = (c) => FindLog.icon(c);
    const byId = (id) => document.getElementById(id);

    const d = feed.dataset;
    const ZERO_UUID = '00000000-0000-0000-0000-000000000000';
    let hasNext = d.hasNext === 'true';
    let nextPage = d.nextPage ? Number(d.nextPage) : null;
    let totalItens = Number(d.totalItens) || 0;
    let loading = false;
    let controller = null;
    let activeCategory = '';

    const searchInput = byId('feedSearch');
    const searchClear = byId('feedSearchClear');
    const sortSelect = byId('feedSort');
    const categoryList = byId('categoryList');
    const mobileChips = byId('mobileCategoryChips');
    const categoryClear = byId('categoryClear');
    const countBadge = byId('feedCount');
    const emptyState = byId('feedEmpty');
    const emptyClear = byId('emptyClear');
    const initialEmpty = byId('feedInitialEmpty');
    const sentinel = byId('feedInfiniteSentinel');

    /* ---------- Categorias agregadas pelo servidor ---------- */
    let categories = [];
    try {
      const parsed = JSON.parse(byId('feedCategoriasData')?.textContent || '[]');
      if (Array.isArray(parsed)) categories = parsed;
    } catch (_) {
      categories = [];
    }

    if (!categories.length) {
      const counts = new Map();
      feed.querySelectorAll('.item-card').forEach((card) => {
        const cat = (card.dataset.categoria || 'Sem categoria').trim();
        counts.set(cat, (counts.get(cat) || 0) + 1);
      });
      categories = [...counts].map(([nome, total]) => ({ nome, total }))
        .sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR'));
    }

    /* ---------- Card de item (JSON → DOM) ---------- */
    const STATUS = {
      1: ['status-perdido', 'Perdido'],
      2: ['status-encontrado', 'Encontrado'],
      3: ['status-devolvido', 'Devolvido'],
    };

    function claimUrl(uuid) {
      return (d.claimUrl || '').replace(ZERO_UUID, encodeURIComponent(uuid || ''));
    }

    function media(item) {
      if (item.contem_dados_sensiveis) {
        return el('div', { class: 'item-card-lgpd' }, [
          icon('bi-shield-lock-fill'),
          el('strong', { text: 'Documento / Cartão Protegido (LGPD)' }),
          el('span', { text: 'Foto ocultada para proteção de dados' }),
        ]);
      }
      const url = item.thumbnail_url || item.foto_url || '';
      if (FindLog.isSafeUrl(url)) {
        return el('img', { src: url, alt: `Foto de ${item.nome || 'item'}`, loading: 'lazy', decoding: 'async' });
      }
      return el('div', { class: 'item-card-nophoto' }, [icon('bi-image'), el('span', { text: 'Sem foto do item' })]);
    }

    function card(item) {
      const [cls, label] = STATUS[Number(item.status)] || ['status-outro', item.status_label || 'Outro'];
      const nome = item.nome || 'Item sem identificação';

      return el('article', {
        class: 'item-card',
        id: `item-${item.codigo || ''}`,
        'data-codigo': item.codigo || '',
        'data-nome': nome,
        'data-categoria': item.categoria || 'Sem categoria',
      }, [
        el('div', { class: 'item-card-media' }, [
          media(item),
          el('span', { class: `status-badge ${cls}`, text: item.status_label || label }),
        ]),
        el('div', { class: 'item-card-body' }, [
          el('div', { class: 'item-card-top' }, [
            el('span', { class: 'item-card-cat' }, [icon('bi-tag'), ' ', item.categoria || 'Sem categoria']),
            el('span', { class: 'item-card-code', text: `#${item.codigo || ''}` }),
          ]),
          el('h2', { class: 'item-card-title', text: nome }),
          el('ul', { class: 'item-card-meta' }, [
            el('li', {}, [icon('bi-geo-alt'), ' ', item.local || 'Local não informado']),
            el('li', {}, [icon('bi-clock'), ' ', item.tempo_atras || item.data_registro_fmt || '']),
          ]),
          el('div', { class: 'item-card-actions' }, [
            el('a', { class: 'btn btn-primary flex-grow-1', href: claimUrl(item.uuid) }, [
              icon('bi-person-raised-hand'), ' É meu',
            ]),
            el('button', {
              type: 'button',
              class: 'btn btn-secondary-custom btn-icon',
              'data-share': true,
              'data-codigo': item.codigo || '',
              'aria-label': `Compartilhar ${nome}`,
            }, icon('bi-share')),
          ]),
        ]),
      ]);
    }

    /* ---------- Busca paginada ---------- */
    async function fetchPage({ page = 1, append = false } = {}) {
      if (loading && append) return;
      if (!append && controller) controller.abort();

      loading = true;
      controller = new AbortController();
      feed.setAttribute('aria-busy', 'true');
      sentinel?.classList.remove('d-none');

      const params = new URLSearchParams({ format: 'json', page: String(page) });
      const term = searchInput?.value.trim();
      if (term) params.set('q', term);
      if (activeCategory) params.set('categoria', activeCategory);
      if (sortSelect?.value) params.set('ordem', sortSelect.value);

      try {
        const resp = await fetch(`${d.feedUrl || window.location.pathname}?${params}`, {
          signal: controller.signal,
          headers: { 'X-Requested-With': 'XMLHttpRequest' },
        });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();

        if (!append) feed.querySelectorAll('.item-card').forEach((n) => n.remove());
        initialEmpty?.remove();

        const frag = document.createDocumentFragment();
        (data.itens || []).forEach((it) => frag.appendChild(card(it)));
        feed.insertBefore(frag, emptyState || null);

        hasNext = Boolean(data.has_next);
        nextPage = data.next_page || null;
        totalItens = Number(data.total_itens) || 0;
        updateChrome();
      } catch (err) {
        if (err.name !== 'AbortError') FindLog.toast('Erro ao carregar os itens. Tente novamente.', 'danger');
      } finally {
        loading = false;
        feed.removeAttribute('aria-busy');
        sentinel?.classList.toggle('d-none', !hasNext);
      }
    }

    function updateChrome() {
      const term = searchInput?.value.trim();
      const filtered = Boolean(term || activeCategory);

      countBadge?.replaceChildren(icon('bi-collection'), ` ${totalItens} ${totalItens === 1 ? 'item' : 'itens'}`);
      searchClear?.classList.toggle('d-none', !term);

      const rendered = feed.querySelectorAll('.item-card').length;
      emptyState?.classList.toggle('d-none', rendered > 0);
      emptyClear?.classList.toggle('d-none', !filtered);
    }

    const reload = () => fetchPage({ page: 1, append: false });

    /* ---------- Categorias (lista lateral + chips mobile) ---------- */
    function selectCategory(nome) {
      activeCategory = activeCategory === nome ? '' : nome;
      renderCategories();
      reload();
    }

    function renderCategories() {
      categoryList?.replaceChildren(
        ...categories.map(({ nome, total }) =>
          el('button', {
            type: 'button',
            class: `feed-cat${activeCategory === nome ? ' is-active' : ''}`,
            'aria-pressed': String(activeCategory === nome),
          }, [
            el('span', { class: 'feed-cat-name', text: nome }),
            el('span', { class: 'feed-cat-count', text: String(total) }),
          ])
        )
      );
      categoryList?.querySelectorAll('.feed-cat').forEach((btn, i) =>
        btn.addEventListener('click', () => selectCategory(categories[i].nome))
      );

      if (mobileChips) {
        const all = el('button', { type: 'button', class: 'chip', 'aria-pressed': String(!activeCategory), text: 'Todas' });
        all.addEventListener('click', () => selectCategory(''));
        const chips = categories.map(({ nome }) => {
          const chip = el('button', { type: 'button', class: 'chip', 'aria-pressed': String(activeCategory === nome), text: nome });
          chip.addEventListener('click', () => selectCategory(nome));
          return chip;
        });
        mobileChips.replaceChildren(all, ...chips);
      }

      if (categoryClear) categoryClear.disabled = !activeCategory;
    }

    /* ---------- Eventos ---------- */
    let debounce = null;
    searchInput?.addEventListener('input', () => {
      searchClear?.classList.toggle('d-none', !searchInput.value.trim());
      clearTimeout(debounce);
      debounce = setTimeout(reload, 350);
    });

    searchClear?.addEventListener('click', () => {
      searchInput.value = '';
      reload();
      searchInput.focus();
    });

    sortSelect?.addEventListener('change', reload);
    categoryClear?.addEventListener('click', () => activeCategory && selectCategory(''));

    emptyClear?.addEventListener('click', () => {
      if (searchInput) searchInput.value = '';
      if (sortSelect) sortSelect.value = 'recent';
      activeCategory = '';
      renderCategories();
      reload();
    });

    // Compartilhar (delegado: funciona para cards do servidor e do JSON)
    feed.addEventListener('click', async (event) => {
      const btn = event.target.closest('[data-share]');
      if (!btn) return;

      const cardEl = btn.closest('.item-card');
      const code = btn.dataset.codigo || cardEl?.dataset.codigo || '';
      const name = cardEl?.dataset.nome || 'Item';
      const url = `${window.location.origin}${window.location.pathname}#item-${encodeURIComponent(code)}`;

      if (navigator.share) {
        navigator.share({ title: 'FindLog', text: `${name} — código #${code}`, url }).catch(() => {});
        return;
      }
      const ok = await FindLog.copy(`${name} — código #${code}\n${url}`);
      FindLog.toast(ok ? 'Link do item copiado!' : 'Não foi possível copiar o link.', ok ? 'success' : 'warning');
    });

    FindLog.infiniteScroll(sentinel, () => {
      if (hasNext && nextPage && !loading) fetchPage({ page: nextPage, append: true });
    });

    renderCategories();
    updateChrome();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initFeed);
  else initFeed();
})();
