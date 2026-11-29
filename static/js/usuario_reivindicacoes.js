document.addEventListener('DOMContentLoaded', () => {
  const STATUS_META = {
    '1': { cls: 'usr-clm-st-pending', icon: 'bi-clock-history' },
    '2': { cls: 'usr-clm-st-review', icon: 'bi-search' },
    '3': { cls: 'usr-clm-st-approved', icon: 'bi-check-circle-fill' },
    '4': { cls: 'usr-clm-st-rejected', icon: 'bi-x-circle-fill' },
    '5': { cls: 'usr-clm-st-completed', icon: 'bi-patch-check-fill' },
    '6': { cls: 'usr-clm-st-canceled', icon: 'bi-slash-circle' }
  };

  /* ------------------------------------------------------------------
     1. Modal de visualização completa (#detalheReivindicacaoModal)
     ------------------------------------------------------------------ */
  const detalheModal = document.getElementById('detalheReivindicacaoModal');

  if (detalheModal) {
    const detalheProtocolo = document.getElementById('detalheProtocolo');
    const detalheData = document.getElementById('detalheData');
    const detalheStatusBadge = document.getElementById('detalheStatusBadge');
    const detalheStatusText = document.getElementById('detalheStatusText');

    const detalheItemFoto = document.getElementById('detalheItemFoto');
    const detalheItemNome = document.getElementById('detalheItemNome');
    const detalheItemCodigo = document.getElementById('detalheItemCodigo');
    const detalheItemCategoriaWrap = document.getElementById('detalheItemCategoriaWrap');
    const detalheItemCategoria = document.getElementById('detalheItemCategoria');
    const detalheItemLocalWrap = document.getElementById('detalheItemLocalWrap');
    const detalheItemLocal = document.getElementById('detalheItemLocal');

    const detalhePedido = document.getElementById('detalhePedido');
    const detalheRespostaBox = document.getElementById('detalheRespostaBox');
    const detalheRespostaAdmin = document.getElementById('detalheRespostaAdmin');
    const detalheDevolucaoBox = document.getElementById('detalheDevolucaoBox');
    const detalheLocalDevolucaoWrap = document.getElementById('detalheLocalDevolucaoWrap');
    const detalheLocalDevolucao = document.getElementById('detalheLocalDevolucao');
    const detalheDataDevolucaoWrap = document.getElementById('detalheDataDevolucaoWrap');
    const detalheDataDevolucao = document.getElementById('detalheDataDevolucao');
    const detalheAnexoBox = document.getElementById('detalheAnexoBox');
    const detalheAnexoLink = document.getElementById('detalheAnexoLink');

    if (detalheItemFoto) {
      detalheItemFoto.addEventListener('error', () => {
        detalheItemFoto.classList.add('usr-clm-hidden');
      });
    }

    detalheModal.addEventListener('show.bs.modal', (event) => {
      const trigger = event.relatedTarget;
      if (!trigger) return;

      const {
        protocolo = '',
        status = '',
        statusLabel = '',
        data = '',
        itemNome = 'Item sem identificação',
        itemCodigo = '',
        itemCategoria = '',
        itemLocal = '',
        itemFoto = '',
        pedido = '',
        respostaAdmin = '',
        localDevolucao = '',
        dataDevolucao = '',
        anexoUrl = ''
      } = trigger.dataset;

      if (detalheProtocolo) {
        detalheProtocolo.textContent = protocolo ? `#${protocolo}` : '#—';
      }

      if (detalheData) {
        detalheData.textContent = data || '';
      }

      if (detalheStatusBadge) {
        Object.values(STATUS_META).forEach((meta) => {
          detalheStatusBadge.classList.remove(meta.cls);
        });
        const meta = STATUS_META[String(status)] || STATUS_META['6'];
        detalheStatusBadge.classList.add(meta.cls);

        const badgeIcon = detalheStatusBadge.querySelector('i');
        if (badgeIcon) {
          badgeIcon.className = `bi ${meta.icon}`;
        }
      }

      if (detalheStatusText) {
        detalheStatusText.textContent = statusLabel || '—';
      }

      if (detalheItemNome) {
        detalheItemNome.textContent = itemNome;
      }

      if (detalheItemCodigo) {
        if (itemCodigo) {
          detalheItemCodigo.textContent = `#${itemCodigo}`;
          detalheItemCodigo.classList.remove('usr-clm-hidden');
        } else {
          detalheItemCodigo.textContent = '';
          detalheItemCodigo.classList.add('usr-clm-hidden');
        }
      }

      if (detalheItemCategoriaWrap && detalheItemCategoria) {
        if (itemCategoria) {
          detalheItemCategoria.textContent = itemCategoria;
          detalheItemCategoriaWrap.classList.remove('usr-clm-hidden');
        } else {
          detalheItemCategoria.textContent = '';
          detalheItemCategoriaWrap.classList.add('usr-clm-hidden');
        }
      }

      if (detalheItemLocalWrap && detalheItemLocal) {
        if (itemLocal) {
          detalheItemLocal.textContent = itemLocal;
          detalheItemLocalWrap.classList.remove('usr-clm-hidden');
        } else {
          detalheItemLocal.textContent = '';
          detalheItemLocalWrap.classList.add('usr-clm-hidden');
        }
      }

      if (detalheItemFoto) {
        if (itemFoto) {
          detalheItemFoto.src = itemFoto;
          detalheItemFoto.alt = `Foto de ${itemNome}`;
          detalheItemFoto.classList.remove('usr-clm-hidden');
        } else {
          detalheItemFoto.removeAttribute('src');
          detalheItemFoto.classList.add('usr-clm-hidden');
        }
      }

      if (detalhePedido) {
        detalhePedido.textContent = pedido || 'Nenhuma justificativa informada.';
      }

      if (detalheRespostaBox && detalheRespostaAdmin) {
        if (respostaAdmin.trim()) {
          detalheRespostaAdmin.textContent = respostaAdmin;
          detalheRespostaBox.classList.remove('usr-clm-hidden');
        } else {
          detalheRespostaAdmin.textContent = '';
          detalheRespostaBox.classList.add('usr-clm-hidden');
        }
      }

      if (detalheDevolucaoBox) {
        const hasLocal = Boolean(localDevolucao.trim());
        const hasData = Boolean(dataDevolucao.trim());

        if (detalheLocalDevolucaoWrap && detalheLocalDevolucao) {
          detalheLocalDevolucao.textContent = localDevolucao;
          detalheLocalDevolucaoWrap.classList.toggle('usr-clm-hidden', !hasLocal);
        }

        if (detalheDataDevolucaoWrap && detalheDataDevolucao) {
          detalheDataDevolucao.textContent = dataDevolucao;
          detalheDataDevolucaoWrap.classList.toggle('usr-clm-hidden', !hasData);
        }

        detalheDevolucaoBox.classList.toggle('usr-clm-hidden', !hasLocal && !hasData);
      }

      if (detalheAnexoBox && detalheAnexoLink) {
        if (anexoUrl.trim()) {
          detalheAnexoLink.href = anexoUrl;
          detalheAnexoBox.classList.remove('usr-clm-hidden');
        } else {
          detalheAnexoLink.setAttribute('href', '#');
          detalheAnexoBox.classList.add('usr-clm-hidden');
        }
      }
    });
  }

  /* ------------------------------------------------------------------
     2. Modal de cancelamento (#cancelarReivindicacaoModal) + submit único
     ------------------------------------------------------------------ */
  const cancelarModal = document.getElementById('cancelarReivindicacaoModal');
  const formCancelar = document.getElementById('formCancelarReivindicacao');
  const btnConfirmar = document.getElementById('btnConfirmarCancelamento');

  function setCancelLoading(isLoading) {
    if (!btnConfirmar) return;

    const labelEl = btnConfirmar.querySelector('.usr-clm-btn-label');
    const loadingEl = btnConfirmar.querySelector('.usr-clm-btn-loading');

    btnConfirmar.disabled = isLoading;
    if (labelEl) labelEl.classList.toggle('usr-clm-hidden', isLoading);
    if (loadingEl) loadingEl.classList.toggle('usr-clm-hidden', !isLoading);
  }

  if (cancelarModal) {
    const cancelarProtocolo = document.getElementById('cancelarProtocolo');
    const cancelarItemCodigo = document.getElementById('cancelarItemCodigo');
    const cancelarItemNome = document.getElementById('cancelarItemNome');

    cancelarModal.addEventListener('show.bs.modal', (event) => {
      const trigger = event.relatedTarget;
      if (!trigger) return;

      const {
        protocolo = '',
        itemNome = 'Item sem identificação',
        itemCodigo = '',
        cancelUrl = ''
      } = trigger.dataset;

      if (formCancelar) {
        formCancelar.action = cancelUrl;
        delete formCancelar.dataset.submitted;
      }
      setCancelLoading(false);

      if (cancelarProtocolo) {
        cancelarProtocolo.textContent = protocolo ? `#${protocolo}` : '#—';
      }

      if (cancelarItemNome) {
        cancelarItemNome.textContent = itemNome;
      }

      if (cancelarItemCodigo) {
        if (itemCodigo) {
          cancelarItemCodigo.textContent = `#${itemCodigo}`;
          cancelarItemCodigo.classList.remove('usr-clm-hidden');
        } else {
          cancelarItemCodigo.textContent = '';
          cancelarItemCodigo.classList.add('usr-clm-hidden');
        }
      }
    });
  }

  if (formCancelar) {
    formCancelar.addEventListener('submit', (event) => {
      if (!formCancelar.getAttribute('action') || formCancelar.dataset.submitted === 'true') {
        event.preventDefault();
        return;
      }

      formCancelar.dataset.submitted = 'true';
      setCancelLoading(true);
    });

    window.addEventListener('pageshow', (event) => {
      if (event.persisted) {
        delete formCancelar.dataset.submitted;
        setCancelLoading(false);
      }
    });
  }
});