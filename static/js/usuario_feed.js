document.addEventListener('DOMContentLoaded', () => {
  const toastStack = document.getElementById('toastStack');

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function showToast(message, iconClass = 'bi-check-circle-fill') {
    if (!toastStack || !message) return;

    const toast = document.createElement('div');
    toast.className = 'usr-toast';
    toast.innerHTML = `<i class="bi ${escapeHtml(iconClass)}" aria-hidden="true"></i><span>${escapeHtml(message)}</span>`;
    toastStack.appendChild(toast);

    setTimeout(() => {
      toast.classList.add('is-leaving');
      toast.addEventListener('transitionend', () => toast.remove(), { once: true });
      setTimeout(() => toast.remove(), 300);
    }, 2600);
  }

  async function copyToClipboard(text) {
    if (!text) return false;

    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (e) {}

    const textarea = document.createElement('textarea');
    textarea.value = text;
    textarea.setAttribute('readonly', '');
    textarea.style.position = 'fixed';
    textarea.style.opacity = '0';
    document.body.appendChild(textarea);
    textarea.select();

    let copied = false;
    try {
      copied = document.execCommand('copy');
    } catch (e) {
      copied = false;
    }
    textarea.remove();
    return copied;
  }

  const feed = document.getElementById('feedGrid');
  if (!feed) return;

  const feedUrl = feed.dataset.feedUrl || window.location.pathname;
  let hasNext = feed.dataset.hasNext === 'true';
  let nextPage = feed.dataset.nextPage ? Number(feed.dataset.nextPage) : null;
  let totalItens = Number(feed.dataset.totalItens) || 0;
  let isLoading = false;
  let abortController = null;

  const searchInput = document.getElementById('feedSearch');
  const searchClear = document.getElementById('feedSearchClear');
  const sortSelect = document.getElementById('feedSort');
  const categoryList = document.getElementById('categoryList');
  const mobileCategoryChips = document.getElementById('mobileCategoryChips');
  const categoryClear = document.getElementById('categoryClear');
  const countBadge = document.getElementById('feedCount');
  const menuFeedCount = document.getElementById('menuFeedCount');
  const emptyState = document.getElementById('feedEmpty');
  const emptyTitle = document.getElementById('feedEmptyTitle');
  const emptyText = document.getElementById('feedEmptyText');
  const emptyClear = document.getElementById('emptyClear');
  const sentinel = document.getElementById('feedInfiniteSentinel');

  const claimModal = document.getElementById('claimModal');
  const claimItemName = document.getElementById('claimItemName');
  const claimItemCode = document.getElementById('claimItemCode');
  const claimItemCodeInline = document.getElementById('claimItemCodeInline');
  const claimItemLocal = document.getElementById('claimItemLocal');
  const claimItemInstitution = document.getElementById('claimItemInstitution');
  const claimCopyCode = document.getElementById('claimCopyCode');

  let activeCategory = '';
  let currentClaimCode = '';

  // Lê as categorias agregadas do servidor; se não houver, extrai dos itens renderizados
  let serverCategories = [];
  const catScript = document.getElementById('feedCategoriasData');
  if (catScript) {
    try {
      const parsed = JSON.parse(catScript.textContent);
      if (Array.isArray(parsed)) serverCategories = parsed;
    } catch (e) {}
  }

  if (serverCategories.length === 0) {
    const counts = new Map();
    feed.querySelectorAll('.usr-post').forEach((post) => {
      const cat = (post.dataset.categoria || 'Sem categoria').trim();
      counts.set(cat, (counts.get(cat) || 0) + 1);
    });
    serverCategories = [...counts.entries()]
      .map(([nome, total]) => ({ nome, total }))
      .sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR'));
  }

  function getStatusMeta(status, statusLabel) {
    const numericStatus = Number(status);
    if (numericStatus === 1) {
      return {
        cls: 'usr-st-lost',
        icon: 'bi-exclamation-circle-fill',
        label: statusLabel || 'Perdido'
      };
    }
    if (numericStatus === 2) {
      return {
        cls: 'usr-st-found',
        icon: 'bi-box-arrow-in-down',
        label: statusLabel || 'Encontrado'
      };
    }
    if (numericStatus === 3) {
      return {
        cls: 'usr-st-returned',
        icon: 'bi-check-circle-fill',
        label: statusLabel || 'Devolvido'
      };
    }
    return {
      cls: 'usr-st-other',
      icon: 'bi-question-circle',
      label: statusLabel || 'Outro'
    };
  }

  /* ------------------------------------------------------------------
     Modal de reivindicação
     ------------------------------------------------------------------ */
  function fillClaimModal(trigger) {
    if (!trigger) return;

    const nome = trigger.dataset.nome || 'Item sem identificação';
    const codigo = trigger.dataset.codigo || '';
    const local = trigger.dataset.local || 'Local não informado';
    const instituicao = trigger.dataset.instituicao || 'a instituição';

    currentClaimCode = codigo;
    if (claimItemName) claimItemName.textContent = nome;
    if (claimItemCode) claimItemCode.textContent = codigo ? `#${codigo}` : '#—';
    if (claimItemCodeInline) claimItemCodeInline.textContent = codigo ? `#${codigo}` : '#—';
    if (claimItemLocal) claimItemLocal.textContent = local;
    if (claimItemInstitution) claimItemInstitution.textContent = instituicao;
    if (claimCopyCode) claimCopyCode.disabled = !codigo;
  }

  if (claimModal) {
    claimModal.addEventListener('show.bs.modal', (event) => {
      fillClaimModal(event.relatedTarget);
    });
  }

  if (claimCopyCode) {
    claimCopyCode.addEventListener('click', async () => {
      if (!currentClaimCode) return;
      const ok = await copyToClipboard(currentClaimCode);
      showToast(
        ok ? `Código #${currentClaimCode} copiado!` : 'Não foi possível copiar o código.',
        ok ? 'bi-check-circle-fill' : 'bi-exclamation-circle-fill'
      );
    });
  }

  /* ------------------------------------------------------------------
     Renderização de card recebido via JSON
     ------------------------------------------------------------------ */
  function createPostElement(item) {
    const article = document.createElement('article');
    article.className = 'usr-post';
    article.id = `item-${item.codigo}`;
    article.dataset.instituicao = item.instituicao_cnpj || '';
    article.dataset.status = item.status;
    article.dataset.categoria = item.categoria || 'Sem categoria';
    article.dataset.codigo = item.codigo || '';
    article.dataset.nome = item.nome || 'Item sem identificação';
    article.dataset.local = item.local || 'Local não informado';
    article.dataset.timestamp = item.timestamp || '';

    const statusMeta = getStatusMeta(item.status, item.status_label);
    const instNome = item.instituicao_nome || 'Instituição';
    const localNome = item.local || 'Local não informado';
    const categoriaNome = item.categoria || 'Sem categoria';
    const itemNome = item.nome || 'Item sem identificação';

    const facts = [
      `<span class="usr-fact" title="${escapeHtml(localNome)}"><i class="bi bi-geo-alt-fill"></i><span>${escapeHtml(localNome)}</span></span>`,
      `<span class="usr-fact" title="Data de registro"><i class="bi bi-calendar3"></i><span>${escapeHtml(item.data_registro_fmt)}</span></span>`,
      item.marca_ou_modelo ? `<span class="usr-fact" title="${escapeHtml(item.marca_ou_modelo)}"><i class="bi bi-upc-scan"></i><span>${escapeHtml(item.marca_ou_modelo)}</span></span>` : '',
      item.cor ? `<span class="usr-fact" title="Cor do item"><i class="bi bi-palette"></i><span>${escapeHtml(item.cor)}</span></span>` : '',
      item.material ? `<span class="usr-fact" title="Material do item"><i class="bi bi-layers"></i><span>${escapeHtml(item.material)}</span></span>` : '',
      item.tamanho ? `<span class="usr-fact" title="Tamanho do item"><i class="bi bi-rulers"></i><span>${escapeHtml(item.tamanho)}</span></span>` : '',
      item.local_guardado ? `<span class="usr-fact" title="Local onde está guardado"><i class="bi bi-box-seam"></i><span>Guardado em ${escapeHtml(item.local_guardado)}</span></span>` : ''
    ].filter(Boolean).join('');

    article.innerHTML = `
      <header class="usr-post-head">
        <div class="usr-post-avatar" aria-hidden="true">${escapeHtml(instNome.slice(0, 1) || 'I')}</div>
        <div class="usr-post-author">
          <span class="usr-post-inst">${escapeHtml(instNome)}</span>
          <span class="usr-post-sub">
            <i class="bi bi-clock" aria-hidden="true"></i>
            <span>${escapeHtml(item.tempo_atras)}</span>
            <span class="usr-post-sub-place">
              <span aria-hidden="true">·</span>
              <i class="bi bi-geo-alt" aria-hidden="true"></i>
              <span>${escapeHtml(localNome)}</span>
            </span>
          </span>
        </div>
        <span class="usr-post-status ${statusMeta.cls}">
          <i class="bi ${statusMeta.icon}"></i> ${escapeHtml(statusMeta.label)}
        </span>
      </header>

      <div class="usr-post-content">
        <div class="usr-post-kicker">
          <span class="usr-post-cat"><i class="bi bi-tag-fill"></i><span>${escapeHtml(categoriaNome)}</span></span>
          <span class="usr-post-code">#${escapeHtml(item.codigo)}</span>
        </div>
        <h2 class="usr-post-title">${escapeHtml(itemNome)}</h2>
        ${item.descricao ? `<p class="usr-post-desc">${escapeHtml(item.descricao)}</p>` : ''}
      </div>

      <div class="usr-post-media">
        <div class="usr-post-media-placeholder" aria-hidden="true">
          <i class="bi bi-image"></i>
          <span>Sem foto do item</span>
        </div>
        ${item.foto_url ? `<img src="${escapeHtml(item.foto_url)}" alt="Foto de ${escapeHtml(itemNome)}" loading="lazy" decoding="async" onerror="this.classList.add('usr-hidden');">` : ''}
      </div>

      <div class="usr-post-facts">${facts}</div>

      <footer class="usr-post-actions">
        <button type="button" class="usr-action usr-action-primary" data-claim
                data-bs-toggle="modal" data-bs-target="#claimModal"
                data-nome="${escapeHtml(itemNome)}"
                data-codigo="${escapeHtml(item.codigo)}"
                data-local="${escapeHtml(localNome)}"
                data-instituicao="${escapeHtml(instNome)}"
                data-categoria="${escapeHtml(categoriaNome)}">
          <i class="bi bi-person-raised-hand"></i>
          <span>É meu, quero reivindicar</span>
        </button>

        <button type="button" class="usr-action usr-action-icon" data-share
                data-codigo="${escapeHtml(item.codigo)}"
                aria-label="Compartilhar ${escapeHtml(itemNome)}">
          <i class="bi bi-share"></i>
        </button>
      </footer>
    `;

    return article;
  }

  /* ------------------------------------------------------------------
     Busca paginada no servidor (append = true no scroll; false no filtro)
     ------------------------------------------------------------------ */
  async function fetchFeedPage({ page = 1, append = false } = {}) {
    if (isLoading && append) return;
    if (!append && abortController) abortController.abort();

    isLoading = true;
    abortController = new AbortController();

    const params = new URLSearchParams();
    params.set('format', 'json');
    params.set('page', String(page));

    const term = searchInput ? searchInput.value.trim() : '';
    if (term) params.set('q', term);
    if (activeCategory) params.set('categoria', activeCategory);
    if (sortSelect && sortSelect.value) params.set('ordem', sortSelect.value);

    if (sentinel) sentinel.classList.remove('usr-hidden');

    try {
      const resp = await fetch(`${feedUrl}?${params.toString()}`, {
        signal: abortController.signal,
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      });
      if (!resp.ok) throw new Error('Falha ao carregar feed');
      const data = await resp.json();

      if (!append) {
        feed.querySelectorAll('.usr-post').forEach((el) => el.remove());
      }

      const fragment = document.createDocumentFragment();
      (data.itens || []).forEach((item) => fragment.appendChild(createPostElement(item)));

      if (emptyState) {
        feed.insertBefore(fragment, emptyState);
      } else {
        feed.appendChild(fragment);
      }

      hasNext = Boolean(data.has_next);
      nextPage = data.next_page || null;
      totalItens = Number(data.total_itens) || 0;

      updateFeedChrome();
    } catch (err) {
      if (err.name !== 'AbortError') {
        console.error(err);
        showToast('Erro ao carregar publicações.', 'bi-exclamation-triangle-fill');
      }
    } finally {
      isLoading = false;
      if (sentinel) sentinel.classList.toggle('usr-hidden', !hasNext);
    }
  }

  function updateFeedChrome() {
    const term = searchInput ? searchInput.value.trim() : '';
    const hasFilter = Boolean(term) || Boolean(activeCategory);

    if (countBadge) {
      countBadge.innerHTML = `<i class="bi bi-collection"></i> ${totalItens} ${totalItens === 1 ? 'item' : 'itens'}`;
    }
    if (menuFeedCount && !hasFilter) {
      menuFeedCount.textContent = String(totalItens);
    }
    if (searchClear) searchClear.classList.toggle('usr-hidden', !term);

    const renderedCount = feed.querySelectorAll('.usr-post').length;

    if (emptyState) {
      emptyState.classList.toggle('usr-hidden', renderedCount > 0);
      if (renderedCount === 0 && emptyTitle && emptyText) {
        emptyTitle.textContent = 'Nenhum item encontrado';
        emptyText.textContent = 'Nenhum item corresponde à busca ou aos filtros selecionados.';
      }
    }
    if (emptyClear) emptyClear.classList.toggle('usr-hidden', !hasFilter);
  }

  /* ------------------------------------------------------------------
     IntersectionObserver: dispara a próxima página ao rolar perto do fim
     ------------------------------------------------------------------ */
  if (sentinel && 'IntersectionObserver' in window) {
    const observer = new IntersectionObserver((entries) => {
      if (entries[0].isIntersecting && hasNext && nextPage && !isLoading) {
        fetchFeedPage({ page: nextPage, append: true });
      }
    }, { rootMargin: '320px 0px' });

    observer.observe(sentinel);
  }

  /* ------------------------------------------------------------------
     Delegação de eventos no #feedGrid (funciona para itens SSR e AJAX)
     ------------------------------------------------------------------ */
  feed.addEventListener('click', (event) => {
    const claimBtn = event.target.closest('[data-claim]');
    if (claimBtn) {
      fillClaimModal(claimBtn);
      return;
    }

    const shareBtn = event.target.closest('[data-share]');
    if (shareBtn) {
      const post = shareBtn.closest('.usr-post');
      const code = shareBtn.dataset.codigo || (post ? post.dataset.codigo : '');
      const name = post ? post.dataset.nome : 'Item';
      const url = `${window.location.origin}${window.location.pathname}#item-${encodeURIComponent(code)}`;

      if (navigator.share) {
        navigator.share({ title: 'FindLog', text: `${name} — código #${code}`, url }).catch(() => {});
      } else {
        copyToClipboard(`${name} — código #${code}\n${url}`).then((ok) => {
          showToast(
            ok ? 'Link do item copiado!' : 'Não foi possível copiar o link.',
            ok ? 'bi-share-fill' : 'bi-exclamation-circle-fill'
          );
        });
      }
    }
  });

  /* ------------------------------------------------------------------
     Debounce na busca + filtros
     ------------------------------------------------------------------ */
  let searchTimer = null;
  if (searchInput) {
    searchInput.addEventListener('input', () => {
      if (searchClear) searchClear.classList.toggle('usr-hidden', !searchInput.value.trim());
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => fetchFeedPage({ page: 1, append: false }), 350);
    });
  }

  if (searchClear) {
    searchClear.addEventListener('click', () => {
      if (!searchInput) return;
      searchInput.value = '';
      fetchFeedPage({ page: 1, append: false });
      searchInput.focus();
    });
  }

  if (sortSelect) {
    sortSelect.addEventListener('change', () => fetchFeedPage({ page: 1, append: false }));
  }

  if (categoryClear) {
    categoryClear.addEventListener('click', () => {
      if (!activeCategory) return;
      activeCategory = '';
      renderCategories();
      fetchFeedPage({ page: 1, append: false });
    });
  }

  if (emptyClear) {
    emptyClear.addEventListener('click', () => {
      if (searchInput) searchInput.value = '';
      activeCategory = '';
      if (sortSelect) sortSelect.value = 'recent';
      renderCategories();
      fetchFeedPage({ page: 1, append: false });
    });
  }

  function renderCategories() {
    if (categoryList) {
      categoryList.innerHTML = '';
      serverCategories.forEach(({ nome, total }) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'usr-cat-item' + (activeCategory === nome ? ' active' : '');
        btn.innerHTML = `<span class="usr-cat-dot"></span><span class="usr-cat-name">${escapeHtml(nome)}</span><span class="usr-cat-count">${total}</span>`;
        btn.addEventListener('click', () => {
          activeCategory = activeCategory === nome ? '' : nome;
          renderCategories();
          fetchFeedPage({ page: 1, append: false });
        });
        categoryList.appendChild(btn);
      });
    }

    if (mobileCategoryChips) {
      mobileCategoryChips.innerHTML = '';
      const allBtn = document.createElement('button');
      allBtn.type = 'button';
      allBtn.className = 'usr-chip' + (activeCategory === '' ? ' active' : '');
      allBtn.textContent = 'Todas';
      allBtn.addEventListener('click', () => {
        activeCategory = '';
        renderCategories();
        fetchFeedPage({ page: 1, append: false });
      });
      mobileCategoryChips.appendChild(allBtn);

      serverCategories.forEach(({ nome }) => {
        const chip = document.createElement('button');
        chip.type = 'button';
        chip.className = 'usr-chip' + (activeCategory === nome ? ' active' : '');
        chip.textContent = nome;
        chip.addEventListener('click', () => {
          activeCategory = activeCategory === nome ? '' : nome;
          renderCategories();
          fetchFeedPage({ page: 1, append: false });
        });
        mobileCategoryChips.appendChild(chip);
      });
    }

    if (categoryClear) categoryClear.disabled = !activeCategory;
  }

  renderCategories();
  updateFeedChrome();
});