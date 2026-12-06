document.addEventListener('DOMContentLoaded', () => {
  const toastStack = document.getElementById('toastStack');

  function sanitizeIconClass(iconClass) {
    return String(iconClass || 'bi-check-circle-fill').replace(/[^a-zA-Z0-9_-]/g, '');
  }

  function isSafeImageUrl(url) {
    if (!url || typeof url !== 'string') return false;
    const trimmed = url.trim();
    return trimmed.startsWith('/') || trimmed.startsWith('http://') || trimmed.startsWith('https://');
  }

  function createIcon(iconClasses) {
    const icon = document.createElement('i');
    icon.className = iconClasses;
    icon.setAttribute('aria-hidden', 'true');
    return icon;
  }

  function showToast(message, iconClass = 'bi-check-circle-fill') {
    if (!toastStack || !message) return;

    const toast = document.createElement('div');
    toast.className = 'usr-toast';
    toast.appendChild(createIcon(`bi ${sanitizeIconClass(iconClass)}`));

    const textSpan = document.createElement('span');
    textSpan.textContent = String(message);
    toast.appendChild(textSpan);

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
     Renderização segura de card recebido via JSON (via DOM API)
     ------------------------------------------------------------------ */
  function createFactChip(iconClass, text, titleText) {
    const span = document.createElement('span');
    span.className = 'usr-fact';
    if (titleText) span.title = String(titleText);
    span.appendChild(createIcon(`bi ${sanitizeIconClass(iconClass)}`));
    const label = document.createElement('span');
    label.textContent = String(text);
    span.appendChild(label);
    return span;
  }

  function createPostElement(item) {
    const article = document.createElement('article');
    article.className = 'usr-post';
    article.id = `item-${item.codigo || ''}`;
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

    // Header
    const header = document.createElement('header');
    header.className = 'usr-post-head';

    const avatar = document.createElement('div');
    avatar.className = 'usr-post-avatar';
    avatar.setAttribute('aria-hidden', 'true');
    avatar.textContent = instNome.slice(0, 1) || 'I';

    const author = document.createElement('div');
    author.className = 'usr-post-author';

    const instSpan = document.createElement('span');
    instSpan.className = 'usr-post-inst';
    instSpan.textContent = instNome;

    const subSpan = document.createElement('span');
    subSpan.className = 'usr-post-sub';
    subSpan.appendChild(createIcon('bi bi-clock'));

    const timeSpan = document.createElement('span');
    timeSpan.textContent = item.tempo_atras || '';
    subSpan.appendChild(timeSpan);

    const placeWrapper = document.createElement('span');
    placeWrapper.className = 'usr-post-sub-place';
    const dotSpan = document.createElement('span');
    dotSpan.setAttribute('aria-hidden', 'true');
    dotSpan.textContent = ' · ';
    placeWrapper.appendChild(dotSpan);
    placeWrapper.appendChild(createIcon('bi bi-geo-alt'));
    const placeSpan = document.createElement('span');
    placeSpan.textContent = localNome;
    placeWrapper.appendChild(placeSpan);
    subSpan.appendChild(placeWrapper);

    author.appendChild(instSpan);
    author.appendChild(subSpan);

    const statusBadge = document.createElement('span');
    statusBadge.className = `usr-post-status ${statusMeta.cls}`;
    statusBadge.appendChild(createIcon(`bi ${sanitizeIconClass(statusMeta.icon)}`));
    statusBadge.appendChild(document.createTextNode(` ${statusMeta.label}`));

    header.appendChild(avatar);
    header.appendChild(author);
    header.appendChild(statusBadge);

    // Content
    const contentDiv = document.createElement('div');
    contentDiv.className = 'usr-post-content';

    const kickerDiv = document.createElement('div');
    kickerDiv.className = 'usr-post-kicker';

    const catSpan = document.createElement('span');
    catSpan.className = 'usr-post-cat';
    catSpan.appendChild(createIcon('bi bi-tag-fill'));
    const catNameSpan = document.createElement('span');
    catNameSpan.textContent = categoriaNome;
    catSpan.appendChild(catNameSpan);

    const codeSpan = document.createElement('span');
    codeSpan.className = 'usr-post-code';
    codeSpan.textContent = `#${item.codigo || ''}`;

    kickerDiv.appendChild(catSpan);
    kickerDiv.appendChild(codeSpan);

    const titleEl = document.createElement('h2');
    titleEl.className = 'usr-post-title';
    titleEl.textContent = itemNome;

    contentDiv.appendChild(kickerDiv);
    contentDiv.appendChild(titleEl);

    if (item.descricao) {
      const descEl = document.createElement('p');
      descEl.className = 'usr-post-desc';
      descEl.textContent = item.descricao;
      contentDiv.appendChild(descEl);
    }

    // Media (prefere thumbnail leve no feed)
    const mediaDiv = document.createElement('div');
    mediaDiv.className = 'usr-post-media';

    const placeholderDiv = document.createElement('div');
    placeholderDiv.className = 'usr-post-media-placeholder';
    placeholderDiv.setAttribute('aria-hidden', 'true');
    placeholderDiv.appendChild(createIcon('bi bi-image'));
    const placeholderText = document.createElement('span');
    placeholderText.textContent = 'Sem foto do item';
    placeholderDiv.appendChild(placeholderText);
    mediaDiv.appendChild(placeholderDiv);

    const imagemUrl = item.thumbnail_url || item.foto_url || '';
    if (isSafeImageUrl(imagemUrl)) {
      const img = document.createElement('img');
      img.src = imagemUrl;
      img.alt = `Foto de ${itemNome}`;
      img.loading = 'lazy';
      img.decoding = 'async';
      img.addEventListener('error', () => img.classList.add('usr-hidden'));
      mediaDiv.appendChild(img);
    }

    // Facts
    const factsDiv = document.createElement('div');
    factsDiv.className = 'usr-post-facts';
    factsDiv.appendChild(createFactChip('bi-geo-alt-fill', localNome, localNome));
    factsDiv.appendChild(createFactChip('bi-calendar3', item.data_registro_fmt || '', 'Data de registro'));
    if (item.marca_ou_modelo) {
      factsDiv.appendChild(createFactChip('bi-upc-scan', item.marca_ou_modelo, item.marca_ou_modelo));
    }
    if (item.cor) {
      factsDiv.appendChild(createFactChip('bi-palette', item.cor, 'Cor do item'));
    }
    if (item.material) {
      factsDiv.appendChild(createFactChip('bi-layers', item.material, 'Material do item'));
    }
    if (item.tamanho) {
      factsDiv.appendChild(createFactChip('bi-rulers', item.tamanho, 'Tamanho do item'));
    }
    if (item.local_guardado) {
      factsDiv.appendChild(createFactChip('bi-box-seam', `Guardado em ${item.local_guardado}`, 'Local onde está guardado'));
    }

    // Footer actions
    const footer = document.createElement('footer');
    footer.className = 'usr-post-actions';

    const claimBtn = document.createElement('button');
    claimBtn.type = 'button';
    claimBtn.className = 'usr-action usr-action-primary';
    claimBtn.dataset.claim = '';
    claimBtn.dataset.bsToggle = 'modal';
    claimBtn.dataset.bsTarget = '#claimModal';
    claimBtn.dataset.nome = itemNome;
    claimBtn.dataset.codigo = item.codigo || '';
    claimBtn.dataset.local = localNome;
    claimBtn.dataset.instituicao = instNome;
    claimBtn.dataset.categoria = categoriaNome;
    claimBtn.appendChild(createIcon('bi bi-person-raised-hand'));
    const claimLabel = document.createElement('span');
    claimLabel.textContent = 'É meu, quero reivindicar';
    claimBtn.appendChild(claimLabel);

    const shareBtn = document.createElement('button');
    shareBtn.type = 'button';
    shareBtn.className = 'usr-action usr-action-icon';
    shareBtn.dataset.share = '';
    shareBtn.dataset.codigo = item.codigo || '';
    shareBtn.setAttribute('aria-label', `Compartilhar ${itemNome}`);
    shareBtn.appendChild(createIcon('bi bi-share'));

    footer.appendChild(claimBtn);
    footer.appendChild(shareBtn);

    article.appendChild(header);
    article.appendChild(contentDiv);
    article.appendChild(mediaDiv);
    article.appendChild(factsDiv);
    article.appendChild(footer);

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
      countBadge.replaceChildren(
        createIcon('bi bi-collection'),
        document.createTextNode(` ${totalItens} ${totalItens === 1 ? 'item' : 'itens'}`)
      );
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
      categoryList.replaceChildren();
      serverCategories.forEach(({ nome, total }) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'usr-cat-item' + (activeCategory === nome ? ' active' : '');

        const dot = document.createElement('span');
        dot.className = 'usr-cat-dot';

        const nameSpan = document.createElement('span');
        nameSpan.className = 'usr-cat-name';
        nameSpan.textContent = nome;

        const countSpan = document.createElement('span');
        countSpan.className = 'usr-cat-count';
        countSpan.textContent = String(total);

        btn.appendChild(dot);
        btn.appendChild(nameSpan);
        btn.appendChild(countSpan);
        btn.addEventListener('click', () => {
          activeCategory = activeCategory === nome ? '' : nome;
          renderCategories();
          fetchFeedPage({ page: 1, append: false });
        });
        categoryList.appendChild(btn);
      });
    }

    if (mobileCategoryChips) {
      mobileCategoryChips.replaceChildren();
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