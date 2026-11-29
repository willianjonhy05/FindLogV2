document.addEventListener('DOMContentLoaded', () => {
  const form = document.getElementById('edtProfileForm');
  const photoInput = document.getElementById('id_foto');
  const clearCheckbox = document.getElementById('foto-clear_id');
  const avatarPreview = document.getElementById('edtAvatarPreview');
  const avatarFallback = document.getElementById('edtAvatarFallback');
  const fileNameBadge = document.getElementById('edtFileName');
  const photoClientError = document.getElementById('edtPhotoClientError');
  const phoneInput = document.getElementById('id_telefone');
  const cpfInput = document.querySelector('[data-edt-cpf]');
  const submitBtn = document.getElementById('edtSubmitBtn');

  let activeObjectUrl = null;

  /* ------------------------------------------------------------------
     1. Preview instantâneo da foto de perfil
     ------------------------------------------------------------------ */
  const ALLOWED_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp']);
  const ALLOWED_EXT_REGEX = /\.(jpe?g|png|webp)$/i;

  function showPhotoError(message) {
    if (!photoClientError) return;
    if (!message) {
      photoClientError.textContent = '';
      photoClientError.classList.add('usr-edt-hidden');
      return;
    }
    photoClientError.textContent = message;
    photoClientError.classList.remove('usr-edt-hidden');
  }

  function showImagePreview(src) {
    if (avatarPreview) {
      avatarPreview.src = src;
      avatarPreview.classList.remove('usr-edt-hidden');
    }
    if (avatarFallback) {
      avatarFallback.classList.add('usr-edt-hidden');
    }
  }

  function showFallbackPreview() {
    if (avatarPreview) {
      avatarPreview.removeAttribute('src');
      avatarPreview.classList.add('usr-edt-hidden');
    }
    if (avatarFallback) {
      avatarFallback.classList.remove('usr-edt-hidden');
    }
  }

  function revokeActiveObjectUrl() {
    if (activeObjectUrl) {
      URL.revokeObjectURL(activeObjectUrl);
      activeObjectUrl = null;
    }
  }

  if (photoInput) {
    photoInput.addEventListener('change', () => {
      showPhotoError('');
      const file = photoInput.files && photoInput.files[0];

      if (!file) {
        revokeActiveObjectUrl();
        if (fileNameBadge) {
          fileNameBadge.textContent = '';
          fileNameBadge.classList.add('usr-edt-hidden');
        }
        const originalSrc = avatarPreview ? avatarPreview.dataset.originalSrc : '';
        if (originalSrc && !(clearCheckbox && clearCheckbox.checked)) {
          showImagePreview(originalSrc);
        } else {
          showFallbackPreview();
        }
        return;
      }

      const isValidMime = file.type ? ALLOWED_TYPES.has(file.type) : false;
      const isValidExt = ALLOWED_EXT_REGEX.test(file.name || '');

      if (!isValidMime && !isValidExt) {
        photoInput.value = '';
        revokeActiveObjectUrl();
        if (fileNameBadge) {
          fileNameBadge.textContent = '';
          fileNameBadge.classList.add('usr-edt-hidden');
        }
        showPhotoError('Formato inválido. Selecione uma imagem JPG, PNG ou WEBP.');
        return;
      }

      if (clearCheckbox && clearCheckbox.checked) {
        clearCheckbox.checked = false;
      }

      revokeActiveObjectUrl();
      activeObjectUrl = URL.createObjectURL(file);
      showImagePreview(activeObjectUrl);

      if (fileNameBadge) {
        fileNameBadge.textContent = file.name;
        fileNameBadge.classList.remove('usr-edt-hidden');
      }
    });
  }

  if (clearCheckbox) {
    clearCheckbox.addEventListener('change', () => {
      showPhotoError('');
      if (clearCheckbox.checked) {
        if (photoInput) photoInput.value = '';
        revokeActiveObjectUrl();
        if (fileNameBadge) {
          fileNameBadge.textContent = '';
          fileNameBadge.classList.add('usr-edt-hidden');
        }
        showFallbackPreview();
      } else {
        const originalSrc = avatarPreview ? avatarPreview.dataset.originalSrc : '';
        if (originalSrc) {
          showImagePreview(originalSrc);
        }
      }
    });
  }

  /* ------------------------------------------------------------------
     2. Máscara dinâmica de telefone: (00) 0000-0000 / (00) 00000-0000
     ------------------------------------------------------------------ */
  function formatPhone(rawValue) {
    const digits = String(rawValue || '').replace(/\D/g, '').slice(0, 11);
    const len = digits.length;

    if (len === 0) return '';
    if (len <= 2) return `(${digits}`;
    if (len <= 6) return `(${digits.slice(0, 2)}) ${digits.slice(2)}`;
    if (len <= 10) return `(${digits.slice(0, 2)}) ${digits.slice(2, 6)}-${digits.slice(6)}`;
    return `(${digits.slice(0, 2)}) ${digits.slice(2, 7)}-${digits.slice(7, 11)}`;
  }

  if (phoneInput) {
    if (phoneInput.value) {
      phoneInput.value = formatPhone(phoneInput.value);
    }

    phoneInput.addEventListener('input', () => {
      phoneInput.value = formatPhone(phoneInput.value);
    });
  }

  /* ------------------------------------------------------------------
     3. Formatação visual do CPF somente leitura: 000.000.000-00
     ------------------------------------------------------------------ */
  function formatCpf(rawValue) {
    const digits = String(rawValue || '').replace(/\D/g, '');
    if (digits.length !== 11) return rawValue;
    return digits.replace(/^(\d{3})(\d{3})(\d{3})(\d{2})$/, '$1.$2.$3-$4');
  }

  if (cpfInput) {
    const currentValue = cpfInput.value.trim();
    if (currentValue && currentValue !== 'Não informado') {
      cpfInput.value = formatCpf(currentValue);
    }
  }

  /* ------------------------------------------------------------------
     4. Prevenção de duplo envio no submit
     ------------------------------------------------------------------ */
  function setSubmitLoading(isLoading) {
    if (!submitBtn) return;

    const labelEl = submitBtn.querySelector('.usr-edt-btn-label');
    const loadingEl = submitBtn.querySelector('.usr-edt-btn-loading');

    submitBtn.disabled = isLoading;
    if (labelEl) labelEl.classList.toggle('usr-edt-hidden', isLoading);
    if (loadingEl) loadingEl.classList.toggle('usr-edt-hidden', !isLoading);
  }

  if (form) {
    form.addEventListener('submit', (event) => {
      if (form.dataset.submitted === 'true') {
        event.preventDefault();
        return;
      }

      form.dataset.submitted = 'true';
      setSubmitLoading(true);
    });

    window.addEventListener('pageshow', (event) => {
      if (event.persisted) {
        delete form.dataset.submitted;
        setSubmitLoading(false);
      }
    });
  }
});