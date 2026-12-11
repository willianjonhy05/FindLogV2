/* ==========================================================================
   FINDLOG — PAGES.JS
   --------------------------------------------------------------------------
   Módulos específicos de telas. Cada módulo é registrado em FindLog.pages
   e executado por app.js apenas quando <body data-page="nome">.
   Carregar DEPOIS de app.js (as bases já fazem isso via block extra_js).

   O feed do usuário tem módulo próprio (usuario_feed.js) por ser extenso.
   ========================================================================== */
(function () {
  'use strict';

  const FindLog = (window.FindLog = window.FindLog || {});
  FindLog.pages = FindLog.pages || {};
  const { el } = FindLog;
  const icon = (c) => FindLog.icon(c);
  const $ = (s, c = document) => c.querySelector(s);
  const $$ = (s, c = document) => Array.from(c.querySelectorAll(s));

  /* ========================================================================
     VITRINE PÚBLICA — filtros e paginação infinita
     ======================================================================== */
  FindLog.pages.vitrine = function () {
    const grid = $('#vitrineGrid');
    const sentinel = $('#vitrineSentinel');

    // Seleção de prédio → recarrega com o parâmetro
    $('[data-vitrine-predio]')?.addEventListener('change', (e) => {
      const url = new URL(window.location.href);
      if (e.target.value) url.searchParams.set('predio', e.target.value);
      else url.searchParams.delete('predio');
      url.searchParams.delete('page');
      window.location.href = url.toString();
    });

    if (!grid || !sentinel) return;

    const d = grid.dataset;
    let hasNext = d.hasNext === 'true';
    let nextPage = d.nextPage ? Number(d.nextPage) : null;
    let loading = false;
    const ZERO_UUID = '00000000-0000-0000-0000-000000000000';

    const claimHref = (uuid) => {
      const path = (d.claimUrl || '').replace(ZERO_UUID, encodeURIComponent(uuid || ''));
      return d.isUsuario === 'true'
        ? path
        : `${d.loginUrl || '/login/'}?next=${encodeURIComponent(path)}&inst=${encodeURIComponent(d.instCnpj || '')}`;
    };

    function media(item) {
      if (item.contem_dados_sensiveis) {
        return el('div', { class: 'item-card-lgpd' }, [
          icon('bi-shield-lock-fill'),
          el('strong', { text: 'Documento / Cartão Protegido (LGPD)' }),
          el('span', { text: 'Foto ocultada para proteção de dados pessoais' }),
        ]);
      }
      if (FindLog.isSafeUrl(item.thumbnail_url)) {
        return el('img', {
          src: item.thumbnail_url,
          alt: `Foto de ${item.nome || 'item encontrado'}`,
          loading: 'lazy',
          decoding: 'async',
        });
      }
      return el('div', { class: 'item-card-nophoto' }, [icon('bi-image'), el('span', { text: 'Sem fotografia' })]);
    }

    function card(item) {
      const desc = item.descricao
        ? el('p', {
            class: 'item-card-desc',
            text: item.descricao.length > 120 ? `${item.descricao.slice(0, 117)}…` : item.descricao,
          })
        : null;
      const local = item.predio ? `Prédio ${item.predio} · ${item.local || ''}` : item.local || 'Local não informado';

      return el('article', { class: 'item-card' }, [
        el('div', { class: 'item-card-media' }, media(item)),
        el('div', { class: 'item-card-body' }, [
          el('div', { class: 'item-card-top' }, [
            el('span', { class: 'item-card-cat' }, [icon('bi-tag'), ' ', item.categoria || 'Sem categoria']),
            el('span', { class: 'item-card-code', text: `#${item.codigo || ''}` }),
          ]),
          el('h2', { class: 'item-card-title', text: item.nome || 'Item sem identificação' }),
          desc,
          el('ul', { class: 'item-card-meta' }, [
            el('li', {}, [icon('bi-geo-alt'), ' ', local]),
            el('li', {}, [icon('bi-calendar3'), ' ', `Encontrado em ${item.data_encontrado_fmt || ''}`]),
          ]),
          el('a', { class: 'btn btn-primary w-100 mt-auto', href: claimHref(item.uuid) }, [
            icon('bi-person-raised-hand'),
            ' Este item é meu',
          ]),
        ]),
      ]);
    }

    async function loadMore() {
      if (!hasNext || !nextPage || loading) return;
      loading = true;
      sentinel.classList.remove('d-none');

      const params = new URLSearchParams(window.location.search);
      params.set('format', 'json');
      params.set('page', String(nextPage));
      const q = $('#vitrineBusca')?.value.trim();
      if (q) params.set('q', q);

      try {
        const resp = await fetch(`${d.vitrineUrl || window.location.pathname}?${params}`, {
          headers: { 'X-Requested-With': 'XMLHttpRequest' },
        });
        if (!resp.ok) throw new Error(resp.status);
        const data = await resp.json();
        const frag = document.createDocumentFragment();
        (data.itens || []).forEach((it) => frag.appendChild(card(it)));
        grid.appendChild(frag);
        hasNext = Boolean(data.has_next);
        nextPage = data.next_page || null;
      } catch (err) {
        hasNext = false;
        FindLog.toast('Não foi possível carregar mais itens. Tente recarregar a página.', 'warning');
      } finally {
        loading = false;
        sentinel.classList.toggle('d-none', !hasNext);
      }
    }

    FindLog.infiniteScroll(sentinel, loadMore);
  };

  /* ------------------------------------------------------------------
     Minhas reivindicações — modais de detalhes e cancelamento
     ------------------------------------------------------------------ */
  pages.reivindicacoes = function () {
    const byId = (id) => document.getElementById(id);
    const STATUS = { 1: 'pendente', 2: 'analise', 3: 'aprovada', 4: 'rejeitada', 5: 'concluida', 6: 'cancelada' };

    const setText = (id, value) => { const n = byId(id); if (n) n.textContent = value || ''; };
    const toggle = (id, show) => byId(id)?.classList.toggle('d-none', !show);

    const detail = byId('detalheReivindicacaoModal');
    detail?.addEventListener('show.bs.modal', (event) => {
      const d = event.relatedTarget?.dataset;
      if (!d) return;

      setText('detalheProtocolo', `#${d.protocolo || '—'}`);
      setText('detalheData', d.data ? `Aberta em ${d.data}` : '');
      setText('detalheStatusText', d.statusLabel || '—');
      const badge = byId('detalheStatusBadge');
      if (badge) badge.className = `status-badge status-${STATUS[d.status] || 'neutro'}`;

      setText('detalheItemNome', d.itemNome);
      setText('detalheItemCategoria', d.itemCategoria);
      toggle('detalheItemCategoriaWrap', d.itemCategoria);
      setText('detalheItemCodigo', d.itemCodigo ? `#${d.itemCodigo}` : '');
      toggle('detalheItemCodigo', d.itemCodigo);
      setText('detalheItemLocal', d.itemLocal);
      toggle('detalheItemLocalWrap', d.itemLocal);

      const foto = byId('detalheItemFoto');
      if (foto) {
        const ok = d.itemFoto && FindLog.isSafeUrl(d.itemFoto);
        if (ok) foto.src = d.itemFoto; else foto.removeAttribute('src');
        foto.classList.toggle('d-none', !ok);
      }

      setText('detalhePedido', d.pedido || 'Nenhuma justificativa registrada.');
      setText('detalheRespostaAdmin', d.respostaAdmin);
      toggle('detalheRespostaBox', d.respostaAdmin);

      setText('detalheLocalDevolucao', d.localDevolucao);
      setText('detalheDataDevolucao', d.dataDevolucao);
      toggle('detalheLocalDevolucaoWrap', d.localDevolucao);
      toggle('detalheDataDevolucaoWrap', d.dataDevolucao);
      toggle('detalheDevolucaoBox', d.localDevolucao || d.dataDevolucao);

      const anexo = byId('detalheAnexoLink');
      const temAnexo = d.anexoUrl && FindLog.isSafeUrl(d.anexoUrl);
      if (anexo) anexo.href = temAnexo ? d.anexoUrl : '#';
      toggle('detalheAnexoBox', temAnexo);
    });

    const cancel = byId('cancelarReivindicacaoModal');
    const form = byId('formCancelarReivindicacao');
    cancel?.addEventListener('show.bs.modal', (event) => {
      const d = event.relatedTarget?.dataset;
      if (!d || !form) return;
      form.action = d.cancelUrl || '';
      setText('cancelarProtocolo', `#${d.protocolo || '—'}`);
      setText('cancelarItemNome', d.itemNome);
      setText('cancelarItemCodigo', d.itemCodigo ? `#${d.itemCodigo}` : '');
      toggle('cancelarItemCodigo', d.itemCodigo);
    });
    // Sem URL de destino, não envia (evita POST para a própria lista)
    form?.addEventListener('submit', (event) => {
      if (!form.getAttribute('action')) event.preventDefault();
    });
  };

  /* ------------------------------------------------------------------
     Abrir reivindicação — termo, contador e anexo
     ------------------------------------------------------------------ */
  pages['abrir-reivindicacao'] = function () {
    const byId = (id) => document.getElementById(id);

    // 1. Termo de responsabilidade aberto automaticamente na 1ª visita
    const modal = byId('avisoResponsabilidadeModal');
    if (modal && modal.dataset.skipAutoModal !== 'true' && window.bootstrap) {
      window.bootstrap.Modal.getOrCreateInstance(modal).show();
    }

    // 2. Contador de caracteres do pedido
    const MIN = 15;
    const pedido = byId('id_pedido');
    const count = byId('opnPedidoCount');
    const hint = byId('opnPedidoHint');
    const updateCount = () => {
      const n = pedido.value.trim().length;
      const ok = n >= MIN;
      if (count) {
        count.textContent = `${n} / ${MIN}+`;
        count.classList.toggle('text-success', ok);
      }
      if (hint) hint.textContent = ok ? 'Mínimo de 15 caracteres atingido' : `Faltam ${MIN - n} caractere${MIN - n === 1 ? '' : 's'}`;
    };
    if (pedido) {
      pedido.addEventListener('input', updateCount);
      updateCount();
    }

    // 3. Anexo: validação (tipo/tamanho) e prévia
    const MAX = 5 * 1024 * 1024;
    const TYPES = ['image/jpeg', 'image/png', 'image/webp', 'application/pdf'];
    const input = byId('id_anexos');
    const box = byId('opnUploadBox');
    const preview = byId('opnFilePreview');
    const img = byId('opnFileThumbImg');
    const pdf = byId('opnFileThumbPdf');
    const errorEl = byId('opnFileClientError');
    let objectUrl = null;

    const fmtSize = (b) => (b < 1024 * 1024 ? `${Math.max(1, Math.round(b / 1024))} KB` : `${(b / 1048576).toFixed(1)} MB`);
    const setError = (msg) => {
      if (!errorEl) return;
      errorEl.textContent = msg || '';
      errorEl.classList.toggle('d-none', !msg);
      input?.classList.toggle('is-invalid', Boolean(msg));
    };
    const reset = () => {
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      objectUrl = null;
      preview?.classList.add('d-none');
      box?.classList.remove('has-preview');
      img?.classList.add('d-none');
      pdf?.classList.add('d-none');
    };

    input?.addEventListener('change', () => {
      setError('');
      reset();
      const file = input.files && input.files[0];
      if (!file) return;

      if (!TYPES.includes(file.type) && !/\.(jpe?g|png|webp|pdf)$/i.test(file.name)) {
        input.value = '';
        setError('Formato inválido. Envie JPG, PNG, WEBP ou PDF.');
        return;
      }
      if (file.size > MAX) {
        input.value = '';
        setError('Arquivo muito grande. O limite é de 5 MB.');
        return;
      }

      byId('opnFileName').textContent = file.name;
      byId('opnFileSize').textContent = fmtSize(file.size);
      if (file.type === 'application/pdf' || /\.pdf$/i.test(file.name)) {
        pdf?.classList.remove('d-none');
      } else if (img) {
        objectUrl = URL.createObjectURL(file);
        img.src = objectUrl;
        img.classList.remove('d-none');
      }
      preview?.classList.remove('d-none');
      box?.classList.add('has-preview');
    });

    byId('opnFileClear')?.addEventListener('click', () => {
      if (input) input.value = '';
      setError('');
      reset();
      input?.focus();
    });
  };

  /* ------------------------------------------------------------------
     Formulário de item (servidor: cadastrar/atualizar)
     - Prévia instantânea da foto (o id do input chega via json_script)
     - Orientação LGPD aberta automaticamente no cadastro (sem erros)
     ------------------------------------------------------------------ */
  pages['item-form'] = function () {
    let inputId = 'id_foto';
    try {
      const raw = document.getElementById('itemFotoInputId')?.textContent;
      if (raw) inputId = JSON.parse(raw) || inputId;
    } catch (_) { /* mantém o padrão */ }

    const input = document.getElementById(inputId);
    const box = document.getElementById('itemFotoPreview');
    const img = document.getElementById('itemFotoPreviewImg');
    let objectUrl = null;

    input?.addEventListener('change', () => {
      const file = input.files && input.files[0];
      if (!file || !img || !box) return;
      if (!file.type.startsWith('image/')) {
        FindLog.toast('Selecione um arquivo de imagem.', 'warning');
        input.value = '';
        return;
      }
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      objectUrl = URL.createObjectURL(file);
      img.src = objectUrl;
      box.classList.remove('d-none');
    });

    const modal = document.getElementById('modalOrientacaoCadastroItem');
    const temErros = document.querySelector('.invalid-feedback.d-block, .alert-danger');
    if (modal && !temErros && window.bootstrap) {
      window.bootstrap.Modal.getOrCreateInstance(modal).show();
    }
  };

  /* ------------------------------------------------------------------
     Cadastro de membro pelo servidor — campo Sala só para "Servidor"
     (valor 3 = Perfil.TipoUsuario.SERVIDOR)
     ------------------------------------------------------------------ */
  /* Cadastro de usuário (servidor e admin): o bloco da sala só aparece
     (e só é obrigatório) quando o tipo escolhido é Servidor (3).
     Marcação: [data-sala-toggle] data-tipo="<id do select de tipo>"
               data-sala="<id do select de sala>" */
  function toggleSalaPorTipo(tipoId, containerEl, salaId) {
    const tipo = document.getElementById(tipoId);
    const sala = document.getElementById(salaId);
    if (!tipo || !containerEl) return;
    const ajustar = () => {
      const ehServidor = tipo.value === '3';
      containerEl.classList.toggle('d-none', !ehServidor);
      if (sala) {
        sala.required = ehServidor;
        if (!ehServidor) sala.value = '';
      }
    };
    tipo.addEventListener('change', ajustar);
    ajustar();
  }

  pages['serv-cadastrar-usuario'] = function () {
    toggleSalaPorTipo('id_tipo', document.getElementById('container-sala'), 'id_sala');
  };

  pages['adm-novo-usuario'] = function () {
    document.querySelectorAll('[data-sala-toggle]').forEach((box) => {
      toggleSalaPorTipo(box.dataset.tipo, box, box.dataset.sala);
    });
  };

  /* ------------------------------------------------------------------
     Edição de perfil com foto (servidor/admin): prévia da nova foto.
     O id do input chega via json_script (#perfilFotoInputId).
     ------------------------------------------------------------------ */
  pages['perfil-foto'] = function () {
    let inputId = 'id_foto';
    try {
      const raw = document.getElementById('perfilFotoInputId')?.textContent;
      if (raw) inputId = JSON.parse(raw) || inputId;
    } catch (_) { /* mantém o padrão */ }

    const input = document.getElementById(inputId);
    const img = document.getElementById('preview-foto-perfil');
    const placeholder = document.getElementById('placeholder-foto-perfil');
    let objectUrl = null;

    input?.addEventListener('change', () => {
      const file = input.files && input.files[0];
      if (!file || !img) return;
      if (!file.type.startsWith('image/')) {
        FindLog.toast('Selecione um arquivo de imagem (PNG, JPG ou WEBP).', 'warning');
        input.value = '';
        return;
      }
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      objectUrl = URL.createObjectURL(file);
      img.src = objectUrl;
      img.classList.remove('d-none');
      placeholder?.classList.add('d-none');
    });
  };
})();
