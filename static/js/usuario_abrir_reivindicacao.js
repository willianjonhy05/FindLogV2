document.addEventListener('DOMContentLoaded', () => {
  /* ------------------------------------------------------------------
     1. Abertura automática do Termo de Responsabilidade
     ------------------------------------------------------------------ */
  const modalEl = document.getElementById('avisoResponsabilidadeModal');

  if (modalEl && modalEl.dataset.skipAutoModal !== 'true' && typeof bootstrap !== 'undefined') {
    const modalInstance = bootstrap.Modal.getOrCreateInstance(modalEl, {
      backdrop: 'static',
      keyboard: false
    });
    modalInstance.show();
  }

  /* ------------------------------------------------------------------
     2. Contador de caracteres ao vivo para #id_pedido (mín. 15)
     ------------------------------------------------------------------ */
  const MIN_PEDIDO_CHARS = 15;
  const pedidoInput = document.getElementById('id_pedido');
  const pedidoCounterRow = document.getElementById('opnPedidoCounter');
  const pedidoHint = document.getElementById('opnPedidoHint');
  const pedidoCount = document.getElementById('opnPedidoCount');

  function updatePedidoCounter() {
    if (!pedidoInput || !pedidoCount || !pedidoCounterRow) return;

    const length = pedidoInput.value.trim().length;
    const isOk = length >= MIN_PEDIDO_CHARS;

    pedidoCount.textContent = `${length} / ${MIN_PEDIDO_CHARS}+`;
    pedidoCounterRow.classList.toggle('usr-opn-counter-ok', isOk);

    if (pedidoHint) {
      if (isOk) {
        pedidoHint.textContent = 'Mínimo de 15 caracteres atingido';
      } else {
        const remaining = MIN_PEDIDO_CHARS - length;
        pedidoHint.textContent = `Faltam ${remaining} ${remaining === 1 ? 'caractere' : 'caracteres'} (mín. ${MIN_PEDIDO_CHARS})`;
      }
    }
  }

  if (pedidoInput) {
    pedidoInput.addEventListener('input', updatePedidoCounter);
    updatePedidoCounter();
  }

  /* ------------------------------------------------------------------
     3. Validação client-side e preview do anexo (#id_anexos)
     ------------------------------------------------------------------ */
  const MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024; // 5 MB
  const ALLOWED_MIME_TYPES = new Set([
    'image/jpeg',
    'image/png',
    'image/webp',
    'application/pdf'
  ]);
  const ALLOWED_EXT_REGEX = /\.(jpe?g|png|webp|pdf)$/i;

  const fileInput = document.getElementById('id_anexos');
  const filePreview = document.getElementById('opnFilePreview');
  const fileThumbImg = document.getElementById('opnFileThumbImg');
  const fileThumbPdf = document.getElementById('opnFileThumbPdf');
  const fileNameEl = document.getElementById('opnFileName');
  const fileSizeEl = document.getElementById('opnFileSize');
  const fileClearBtn = document.getElementById('opnFileClear');
  const fileErrorEl = document.getElementById('opnFileClientError');

  let activeObjectUrl = null;

  function revokeActiveObjectUrl() {
    if (activeObjectUrl) {
      URL.revokeObjectURL(activeObjectUrl);
      activeObjectUrl = null;
    }
  }

  function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1).replace('.', ',')} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2).replace('.', ',')} MB`;
  }

  function showFileError(message) {
    if (!fileErrorEl) return;
    if (!message) {
      fileErrorEl.textContent = '';
      fileErrorEl.classList.add('usr-opn-hidden');
      return;
    }
    fileErrorEl.textContent = message;
    fileErrorEl.classList.remove('usr-opn-hidden');
  }

  function clearFileSelection() {
    if (fileInput) fileInput.value = '';
    revokeActiveObjectUrl();

    if (fileThumbImg) {
      fileThumbImg.removeAttribute('src');
      fileThumbImg.classList.add('usr-opn-hidden');
    }
    if (fileThumbPdf) fileThumbPdf.classList.add('usr-opn-hidden');
    if (filePreview) filePreview.classList.add('usr-opn-hidden');
    if (fileNameEl) fileNameEl.textContent = '';
    if (fileSizeEl) fileSizeEl.textContent = '';
  }

  if (fileInput) {
    fileInput.addEventListener('change', () => {
      showFileError('');
      const file = fileInput.files && fileInput.files[0];

      if (!file) {
        clearFileSelection();
        return;
      }

      const isValidMime = file.type ? ALLOWED_MIME_TYPES.has(file.type) : false;
      const isValidExt = ALLOWED_EXT_REGEX.test(file.name || '');

      if (!isValidMime && !isValidExt) {
        clearFileSelection();
        showFileError('Formato inválido. Envie apenas arquivos JPG, PNG, WEBP ou PDF.');
        return;
      }

      if (file.size > MAX_FILE_SIZE_BYTES) {
        clearFileSelection();
        showFileError('O arquivo ultrapassa o limite máximo de 5 MB.');
        return;
      }

      revokeActiveObjectUrl();

      if (fileNameEl) fileNameEl.textContent = file.name;
      if (fileSizeEl) fileSizeEl.textContent = formatBytes(file.size);

      const isPdf = file.type === 'application/pdf' || /\.pdf$/i.test(file.name || '');

      if (isPdf) {
        if (fileThumbImg) {
          fileThumbImg.removeAttribute('src');
          fileThumbImg.classList.add('usr-opn-hidden');
        }
        if (fileThumbPdf) fileThumbPdf.classList.remove('usr-opn-hidden');
      } else {
        activeObjectUrl = URL.createObjectURL(file);
        if (fileThumbPdf) fileThumbPdf.classList.add('usr-opn-hidden');
        if (fileThumbImg) {
          fileThumbImg.src = activeObjectUrl;
          fileThumbImg.classList.remove('usr-opn-hidden');
        }
      }

      if (filePreview) filePreview.classList.remove('usr-opn-hidden');
    });
  }

  if (fileClearBtn) {
    fileClearBtn.addEventListener('click', () => {
      showFileError('');
      clearFileSelection();
    });
  }

  /* ------------------------------------------------------------------
     4. Prevenção de duplo envio no submit do formulário
     ------------------------------------------------------------------ */
  const claimForm = document.getElementById('opnClaimForm');
  const submitBtn = document.getElementById('opnSubmitBtn');

  function setSubmitLoading(isLoading) {
    if (!submitBtn) return;

    const labelEl = submitBtn.querySelector('.usr-opn-btn-label');
    const loadingEl = submitBtn.querySelector('.usr-opn-btn-loading');

    submitBtn.disabled = isLoading;
    if (labelEl) labelEl.classList.toggle('usr-opn-hidden', isLoading);
    if (loadingEl) loadingEl.classList.toggle('usr-opn-hidden', !isLoading);
  }

  if (claimForm) {
    claimForm.addEventListener('submit', (event) => {
      if (claimForm.dataset.submitted === 'true') {
        event.preventDefault();
        return;
      }

      claimForm.dataset.submitted = 'true';
      setSubmitLoading(true);
    });

    window.addEventListener('pageshow', (event) => {
      if (event.persisted) {
        delete claimForm.dataset.submitted;
        setSubmitLoading(false);
      }
    });
  }
});