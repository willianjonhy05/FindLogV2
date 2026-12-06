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

  function formatCnpj(rawValue) {
    const digits = String(rawValue || '').replace(/\D/g, '');
    if (digits.length !== 14) return rawValue;
    return digits.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
  }

  // Formata CNPJs exibidos apenas com dígitos
  document.querySelectorAll('[data-prf-cnpj]').forEach((el) => {
    const original = el.textContent.trim();
    if (original && original !== 'Não informado') {
      el.textContent = formatCnpj(original);
    }
  });

  // Cópia de CNPJ ou código de item com feedback visual e toast
  document.querySelectorAll('[data-prf-copy]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const value = btn.dataset.prfCopy;
      const label = btn.dataset.prfCopyLabel || 'Valor';
      if (!value) return;

      const textToCopy = label === 'CNPJ' ? formatCnpj(value) : value;
      const ok = await copyToClipboard(textToCopy);

      if (ok) {
        const icon = btn.querySelector('i');
        const previousClass = icon ? icon.className : '';

        btn.classList.add('is-copied');
        if (icon) icon.className = 'bi bi-check-lg';

        setTimeout(() => {
          btn.classList.remove('is-copied');
          if (icon && previousClass) icon.className = previousClass;
        }, 1600);
      }

      showToast(
        ok ? `${label} copiado!` : `Não foi possível copiar ${label.toLowerCase()}.`,
        ok ? 'bi-check-circle-fill' : 'bi-exclamation-circle-fill'
      );
    });
  });

  // Prevenção segura caso os links de ação ainda estejam com href="#"
  document.querySelectorAll('[data-prf-soon]').forEach((link) => {
    link.addEventListener('click', (event) => {
      const href = link.getAttribute('href');
      if (href === '#' && !link.hasAttribute('data-bs-toggle')) {
        event.preventDefault();
        const featureName = link.dataset.prfSoon || 'Esta ação';
        showToast(`${featureName} estará disponível em breve.`, 'bi-info-circle-fill');
      }
    });
  });
});