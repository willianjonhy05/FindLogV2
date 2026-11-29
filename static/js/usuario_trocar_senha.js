document.addEventListener('DOMContentLoaded', () => {
  const form = document.getElementById('pwdChangeForm');
  const oldPasswordInput = document.getElementById('id_old_password');
  const newPassword1Input = document.getElementById('id_new_password1');
  const newPassword2Input = document.getElementById('id_new_password2');
  const submitBtn = document.getElementById('pwdSubmitBtn');

  const ruleMinLength = document.querySelector('[data-pwd-rule="min-length"]');
  const ruleNotNumeric = document.querySelector('[data-pwd-rule="not-numeric"]');
  const ruleMatch = document.querySelector('[data-pwd-rule="match"]');

  /* ------------------------------------------------------------------
     1. Alternância de visibilidade (mostrar / ocultar senha)
     ------------------------------------------------------------------ */
  document.querySelectorAll('.usr-pwd-toggle[data-pwd-target]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const targetId = btn.dataset.pwdTarget;
      const input = targetId ? document.getElementById(targetId) : null;
      if (!input) return;

      const isCurrentlyHidden = input.type === 'password';
      input.type = isCurrentlyHidden ? 'text' : 'password';

      btn.setAttribute('aria-pressed', String(isCurrentlyHidden));
      btn.setAttribute(
        'aria-label',
        isCurrentlyHidden ? 'Ocultar senha' : 'Mostrar senha'
      );

      const icon = btn.querySelector('i');
      if (icon) {
        icon.className = isCurrentlyHidden ? 'bi bi-eye-slash' : 'bi bi-eye';
      }
    });
  });

  /* ------------------------------------------------------------------
     2. Validação visual em tempo real dos requisitos da nova senha
     ------------------------------------------------------------------ */
  function setRuleState(ruleElement, state) {
    if (!ruleElement) return;

    ruleElement.classList.remove('usr-pwd-rule-valid', 'usr-pwd-rule-invalid');
    const icon = ruleElement.querySelector('i');

    if (state === 'valid') {
      ruleElement.classList.add('usr-pwd-rule-valid');
      if (icon) icon.className = 'bi bi-check-circle-fill';
    } else if (state === 'invalid') {
      ruleElement.classList.add('usr-pwd-rule-invalid');
      if (icon) icon.className = 'bi bi-x-circle-fill';
    } else if (icon) {
      icon.className = 'bi bi-circle';
    }
  }

  function updatePasswordRules() {
    const val1 = newPassword1Input ? newPassword1Input.value : '';
    const val2 = newPassword2Input ? newPassword2Input.value : '';

    if (val1.length === 0) {
      setRuleState(ruleMinLength, 'neutral');
      setRuleState(ruleNotNumeric, 'neutral');
    } else {
      setRuleState(ruleMinLength, val1.length >= 8 ? 'valid' : 'invalid');
      setRuleState(ruleNotNumeric, !/^\d+$/.test(val1) ? 'valid' : 'invalid');
    }

    if (val2.length === 0) {
      setRuleState(ruleMatch, 'neutral');
    } else {
      setRuleState(ruleMatch, val1.length > 0 && val1 === val2 ? 'valid' : 'invalid');
    }
  }

  if (newPassword1Input) {
    newPassword1Input.addEventListener('input', updatePasswordRules);
  }

  if (newPassword2Input) {
    newPassword2Input.addEventListener('input', updatePasswordRules);
  }

  updatePasswordRules();

  /* ------------------------------------------------------------------
     3. Prevenção de duplo envio no submit
     ------------------------------------------------------------------ */
  function setSubmitLoading(isLoading) {
    if (!submitBtn) return;

    const labelEl = submitBtn.querySelector('.usr-pwd-btn-label');
    const loadingEl = submitBtn.querySelector('.usr-pwd-btn-loading');

    submitBtn.disabled = isLoading;
    if (labelEl) labelEl.classList.toggle('usr-pwd-hidden', isLoading);
    if (loadingEl) loadingEl.classList.toggle('usr-pwd-hidden', !isLoading);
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

    // Restaura estado caso o navegador utilize o cache de histórico (bfcache)
    window.addEventListener('pageshow', (event) => {
      if (event.persisted) {
        delete form.dataset.submitted;
        setSubmitLoading(false);
        if (oldPasswordInput) oldPasswordInput.type = 'password';
        if (newPassword1Input) newPassword1Input.type = 'password';
        if (newPassword2Input) newPassword2Input.type = 'password';
      }
    });
  }
});