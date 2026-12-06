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

    const icon = document.createElement('i');
    icon.className = `bi ${String(iconClass).replace(/[^a-zA-Z0-9_-]/g, '')}`;
    icon.setAttribute('aria-hidden', 'true');

    const span = document.createElement('span');
    span.textContent = String(message);

    toast.appendChild(icon);
    toast.appendChild(span);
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

  /* ------------------------------------------------------------------
     1. Copiar protocolo ou código do item
     ------------------------------------------------------------------ */
  document.querySelectorAll('[data-det-copy]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const value = btn.dataset.detCopy;
      const label = btn.dataset.detCopyLabel || 'Valor';
      if (!value) return;

      const ok = await copyToClipboard(value);

      if (ok) {
        const icon = btn.querySelector('i');
        const labelSpan = btn.querySelector('span');
        const previousIcon = icon ? icon.className : '';
        const previousText = labelSpan ? labelSpan.textContent : '';

        btn.classList.add('is-copied');
        if (icon) icon.className = 'bi bi-check-lg';
        if (btn.classList.contains('usr-det-btn-copy') && labelSpan) {
          labelSpan.textContent = 'Protocolo copiado!';
        }

        setTimeout(() => {
          btn.classList.remove('is-copied');
          if (icon && previousIcon) icon.className = previousIcon;
          if (btn.classList.contains('usr-det-btn-copy') && labelSpan && previousText) {
            labelSpan.textContent = previousText;
          }
        }, 1800);
      }

      showToast(
        ok ? `${label} copiado!` : `Não foi possível copiar ${label.toLowerCase()}.`,
        ok ? 'bi-check-circle-fill' : 'bi-exclamation-circle-fill'
      );
    });
  });

  /* ------------------------------------------------------------------
     2. Prevenção de duplo envio no cancelamento (#formCancelarDetalhe)
     ------------------------------------------------------------------ */
  const cancelForm = document.getElementById('formCancelarDetalhe');
  const cancelSubmitBtn = document.getElementById('btnCancelarDetalhe');

  function setCancelLoading(isLoading) {
    if (!cancelSubmitBtn) return;

    const labelEl = cancelSubmitBtn.querySelector('.usr-det-btn-label');
    const loadingEl = cancelSubmitBtn.querySelector('.usr-det-btn-loading');

    cancelSubmitBtn.disabled = isLoading;
    if (labelEl) labelEl.classList.toggle('usr-det-hidden', isLoading);
    if (loadingEl) loadingEl.classList.toggle('usr-det-hidden', !isLoading);
  }

  if (cancelForm) {
    cancelForm.addEventListener('submit', (event) => {
      if (cancelForm.dataset.submitted === 'true') {
        event.preventDefault();
        return;
      }

      cancelForm.dataset.submitted = 'true';
      setCancelLoading(true);
    });

    window.addEventListener('pageshow', (event) => {
      if (event.persisted) {
        delete cancelForm.dataset.submitted;
        setCancelLoading(false);
      }
    });
  }
});