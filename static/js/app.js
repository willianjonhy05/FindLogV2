/* ==========================================================================
   FINDLOG — APP.JS
   --------------------------------------------------------------------------
   Script global carregado em todas as páginas (depois do bootstrap.bundle).
   Substitui: auth-password-toggle.js, formatar_dados.js,
   confirmar_exclusao.js, copiar_links_convite.js, modal_convites_qrcode.js,
   modal_status_usuario.js, modais_salas.js e dashboard.js.

   Cada módulo é independente e só age se encontrar seus elementos na
   página — por isso pode ser carregado em qualquer tela sem efeitos
   colaterais.

   API pública (window.FindLog):
     FindLog.format.cpf/cnpj/telefone/data(valor)
     FindLog.toast(mensagem, tipo = 'info')   tipos: success|info|warning|danger
     FindLog.copy(texto) → Promise<boolean>
     FindLog.pages[nome] = fn   → executada quando <body data-page="nome">
   ========================================================================== */
(function () {
  'use strict';

  const FindLog = (window.FindLog = window.FindLog || {});
  FindLog.pages = FindLog.pages || {};

  const $ = (sel, ctx = document) => ctx.querySelector(sel);
  const $$ = (sel, ctx = document) => Array.from(ctx.querySelectorAll(sel));

  /* ------------------------------------------------------------------------
     1. FORMATADORES (CPF, CNPJ, telefone, data)
     ------------------------------------------------------------------------ */
  const digits = (v, max) => String(v ?? '').replace(/\D/g, '').slice(0, max);

  FindLog.format = {
    /** 00.000.000/0000-00 (progressivo) */
    cnpj(v) {
      const d = digits(v, 14);
      if (d.length > 12) return d.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{1,2})$/, '$1.$2.$3/$4-$5');
      if (d.length > 8) return d.replace(/^(\d{2})(\d{3})(\d{3})(\d{1,4})$/, '$1.$2.$3/$4');
      if (d.length > 5) return d.replace(/^(\d{2})(\d{3})(\d{1,3})$/, '$1.$2.$3');
      if (d.length > 2) return d.replace(/^(\d{2})(\d{1,3})$/, '$1.$2');
      return d;
    },

    /** 000.000.000-00 (progressivo) */
    cpf(v) {
      const d = digits(v, 11);
      if (d.length > 9) return d.replace(/^(\d{3})(\d{3})(\d{3})(\d{1,2})$/, '$1.$2.$3-$4');
      if (d.length > 6) return d.replace(/^(\d{3})(\d{3})(\d{1,3})$/, '$1.$2.$3');
      if (d.length > 3) return d.replace(/^(\d{3})(\d{1,3})$/, '$1.$2');
      return d;
    },

    /** (00) 0000-0000 ou (00) 00000-0000 (progressivo) */
    telefone(v) {
      const d = digits(v, 11);
      if (!d.length) return '';
      if (d.length <= 2) return `(${d}`;
      if (d.length <= 6) return `(${d.slice(0, 2)}) ${d.slice(2)}`;
      if (d.length <= 10) return `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}`;
      return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7, 11)}`;
    },

    /** AAAA-MM-DD → DD/MM/AAAA (outros formatos são mantidos) */
    data(v) {
      if (!v) return 'Não informada';
      const t = String(v).trim();
      if (/^\d{4}-\d{2}-\d{2}$/.test(t)) {
        const [a, m, d] = t.split('-');
        return `${d}/${m}/${a}`;
      }
      return v;
    },
  };

  /** Aplica um formatador a inputs (ao digitar) ou a texto estático. */
  function bindFormatter(selector, fn) {
    $$(selector).forEach((el) => {
      if (el.dataset.flFormatted) return;
      el.dataset.flFormatted = '1';

      // Só formata valores que contenham dígitos (preserva "Não informado")
      if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') {
        if (/\d/.test(el.value)) el.value = fn(el.value);
        el.addEventListener('input', () => {
          el.value = fn(el.value);
        });
      } else if (/\d/.test(el.textContent)) {
        el.textContent = fn(el.textContent.trim());
      }
    });
  }

  function initFormatters() {
    bindFormatter('.cnpj-format, #cnpj, #id_cnpj, input[name="cnpj"]', FindLog.format.cnpj);
    bindFormatter('.cpf-format, #cpf, #id_cpf, input[name="cpf"]', FindLog.format.cpf);
    bindFormatter('.telefone-format, #telefone, #id_telefone, input[name="telefone"]', FindLog.format.telefone);

    $$('.data').forEach((el) => {
      if (el.textContent.trim()) el.textContent = FindLog.format.data(el.textContent.trim());
    });
  }

  /* ------------------------------------------------------------------------
     2. TOASTS / MENSAGENS DO DJANGO
     ------------------------------------------------------------------------ */
  const TOAST_ICONS = {
    success: 'bi-check-circle-fill',
    warning: 'bi-exclamation-triangle-fill',
    danger: 'bi-x-circle-fill',
    error: 'bi-x-circle-fill',
    info: 'bi-info-circle-fill',
  };

  function dismissToast(toast) {
    if (!toast || toast.classList.contains('is-leaving')) return;
    toast.classList.add('is-leaving');
    const remove = () => toast.remove();
    toast.addEventListener('animationend', remove, { once: true });
    setTimeout(remove, 400); // fallback (ex.: movimento reduzido)
  }

  /** Mensagens de erro permanecem até o usuário fechar (WCAG 2.2.1). */
  function scheduleDismiss(toast) {
    const isError = /fl-toast-(danger|error)/.test(toast.className);
    if (isError) return;

    let timer = setTimeout(() => dismissToast(toast), 6000);
    // Pausa enquanto o usuário interage com a mensagem
    const pause = () => clearTimeout(timer);
    const resume = () => {
      clearTimeout(timer);
      timer = setTimeout(() => dismissToast(toast), 3000);
    };
    toast.addEventListener('mouseenter', pause);
    toast.addEventListener('focusin', pause);
    toast.addEventListener('mouseleave', resume);
    toast.addEventListener('focusout', resume);
  }

  function ensureToastRegion() {
    let region = $('#fl-toasts');
    if (!region) {
      region = document.createElement('div');
      region.id = 'fl-toasts';
      region.className = 'fl-toasts';
      region.setAttribute('aria-live', 'polite');
      document.body.appendChild(region);
    }
    return region;
  }

  FindLog.toast = function (message, type = 'info') {
    const kind = TOAST_ICONS[type] ? type : 'info';
    const toast = document.createElement('div');
    toast.className = `fl-toast fl-toast-${kind}`;
    toast.setAttribute('role', kind === 'danger' || kind === 'error' ? 'alert' : 'status');

    const icon = document.createElement('i');
    icon.className = `bi ${TOAST_ICONS[kind]} fl-toast-icon`;
    icon.setAttribute('aria-hidden', 'true');

    const body = document.createElement('div');
    body.className = 'fl-toast-body';
    body.textContent = message;

    const close = document.createElement('button');
    close.type = 'button';
    close.className = 'btn-close';
    close.setAttribute('aria-label', 'Fechar mensagem');

    toast.append(icon, body, close);
    ensureToastRegion().appendChild(toast);
    scheduleDismiss(toast);
    return toast;
  };

  function initToasts() {
    // Fechar por clique (delegado — funciona para toasts criados depois)
    document.addEventListener('click', (e) => {
      const btn = e.target.closest('.fl-toast .btn-close');
      if (btn) dismissToast(btn.closest('.fl-toast'));
    });

    $$('.fl-toast').forEach(scheduleDismiss);
  }

  /* ------------------------------------------------------------------------
     3. GAVETA DE NAVEGAÇÃO (sidebar no mobile)
        [data-fl-drawer-toggle="id"]  abre/fecha
        [data-fl-drawer-close]        fecha
     ------------------------------------------------------------------------ */
  function initDrawer() {
    const toggles = $$('[data-fl-drawer-toggle]');
    if (!toggles.length) return;

    const drawer = document.getElementById(toggles[0].dataset.flDrawerToggle);
    const backdrop = $('.fl-backdrop');
    if (!drawer) return;

    const desktop = window.matchMedia('(min-width: 992px)');
    let lastFocus = null;

    const setOpen = (open) => {
      drawer.classList.toggle('is-open', open);
      backdrop?.classList.toggle('is-open', open);
      document.body.classList.toggle('fl-drawer-open', open);
      toggles.forEach((t) => t.setAttribute('aria-expanded', String(open)));

      if (open) {
        lastFocus = document.activeElement;
        (drawer.querySelector('.fl-nav-link.active') || drawer.querySelector('a, button'))?.focus();
      } else if (lastFocus && !desktop.matches) {
        lastFocus.focus();
      }
    };

    toggles.forEach((t) =>
      t.addEventListener('click', () => setOpen(!drawer.classList.contains('is-open')))
    );
    backdrop?.addEventListener('click', () => setOpen(false));
    $$('[data-fl-drawer-close]').forEach((b) => b.addEventListener('click', () => setOpen(false)));

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && drawer.classList.contains('is-open')) setOpen(false);
    });

    // Ao chegar no desktop, limpa o estado da gaveta
    desktop.addEventListener('change', (e) => {
      if (e.matches) setOpen(false);
    });
  }

  /** Busca do cabeçalho no mobile: [data-fl-search-toggle] abre a linha. */
  function initHeaderSearch() {
    const toggle = $('[data-fl-search-toggle]');
    const panel = $('.fl-header-search');
    if (!toggle || !panel) return;

    toggle.addEventListener('click', () => {
      const open = panel.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', String(open));
      if (open) panel.querySelector('input')?.focus();
    });
  }

  /* ------------------------------------------------------------------------
     4. MOSTRAR/OCULTAR SENHA
        .auth-password-toggle | .toggle-senha  (data-target="id_do_input")
     ------------------------------------------------------------------------ */
  function initPasswordToggles() {
    $$('.auth-password-toggle, .toggle-senha').forEach((toggle) => {
      toggle.addEventListener('click', () => {
        const targetId = toggle.getAttribute('data-target');
        let input = targetId ? document.getElementById(targetId) : null;

        if (!input) {
          const wrapper = toggle.closest('.password-container, .campo-senha, .auth-input-group');
          input = wrapper?.querySelector('input[type="password"], input[type="text"]') || null;
        }
        if (!input && toggle.id === 'toggleSenha') input = document.getElementById('senha');
        if (!input) return;

        const showing = input.type === 'password';
        input.type = showing ? 'text' : 'password';

        const icon = toggle.querySelector('i');
        if (icon) {
          icon.classList.toggle('bi-eye', !showing);
          icon.classList.toggle('bi-eye-slash', showing);
        }
        toggle.setAttribute('aria-label', showing ? 'Esconder senha' : 'Mostrar senha');
        toggle.setAttribute('aria-pressed', String(showing));
      });
    });
  }

  /* ------------------------------------------------------------------------
     5. FORMULÁRIOS: validação visual, e-mail e estado de carregamento
     ------------------------------------------------------------------------ */
  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  function markInvalid(field, invalid) {
    if (!field.classList) return;
    field.classList.toggle('is-invalid', invalid);
    if (invalid) field.setAttribute('aria-invalid', 'true');
    else field.removeAttribute('aria-invalid');
  }

  function initForms() {
    // Campo inválido segundo a validação nativa do navegador → destaque visual
    document.addEventListener(
      'invalid',
      (e) => {
        if (e.target.matches('input, select, textarea')) markInvalid(e.target, true);
      },
      true
    );

    // Ao corrigir o campo, remove o destaque (inclui erros vindos do Django)
    document.addEventListener('input', (e) => {
      const f = e.target;
      if (f.classList?.contains('is-invalid') && (!f.willValidate || f.checkValidity())) {
        markInvalid(f, false);
      }
    });

    // E-mail: feedback ao sair do campo
    $$('#email, input[type="email"]').forEach((input) => {
      input.addEventListener('blur', () => {
        const v = input.value.trim();
        markInvalid(input, v !== '' && !EMAIL_RE.test(v));
      });
    });

    // Envio: impede duplo clique e mostra indicador de carregamento.
    // Executa na fase de bubbling no document, ou seja, depois dos
    // handlers da própria página — se algum deles cancelar o envio
    // (preventDefault) ou já tratar o carregamento, nada é feito aqui.
    document.addEventListener('submit', (e) => {
      const form = e.target;
      if (!(form instanceof HTMLFormElement)) return;
      if (form.hasAttribute('data-no-loading')) return;

      if (form.dataset.flSubmitting === '1') {
        e.preventDefault(); // segundo envio enquanto o primeiro está em curso
        return;
      }
      if (e.defaultPrevented) return;

      form.dataset.flSubmitting = '1';
      form.setAttribute('aria-busy', 'true');

      const btn =
        e.submitter ||
        form.querySelector('button[type="submit"], button:not([type]), input[type="submit"]');

      // Não desabilitamos o botão: um <button name/value> desabilitado não
      // seria enviado ao Django. Usamos uma classe visual + aria-disabled.
      if (btn && btn.tagName === 'BUTTON' && !btn.disabled && !btn.querySelector('.spinner-border')) {
        btn.classList.add('is-loading');
        btn.setAttribute('aria-disabled', 'true');
      }

      // Downloads/exportações não trocam de página: libera após alguns segundos
      setTimeout(() => resetForm(form), 8000);
    });

    // Voltar pelo histórico (bfcache) restaura os formulários
    window.addEventListener('pageshow', (e) => {
      if (e.persisted) $$('form[data-fl-submitting]').forEach(resetForm);
    });
  }

  function resetForm(form) {
    delete form.dataset.flSubmitting;
    form.removeAttribute('aria-busy');
    $$('.is-loading', form).forEach((b) => {
      b.classList.remove('is-loading');
      b.removeAttribute('aria-disabled');
    });
  }

  /* ------------------------------------------------------------------------
     6. CONFIRMAÇÃO DE EXCLUSÃO
        Modal #modalConfirmarExclusao + botões .btn-delete (data-nome).
        Funciona com links (GET) e com botões dentro de <form> (POST).
     ------------------------------------------------------------------------ */
  function initDeleteConfirm() {
    const modalEl = document.getElementById('modalConfirmarExclusao');
    if (!modalEl || !window.bootstrap) return;

    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    const nameEl = document.getElementById('modalItemNome');
    const confirmBtn = document.getElementById('modalBtnConfirmar');
    let targetForm = null;
    let targetUrl = null;

    $$('.btn-delete').forEach((button) => {
      button.addEventListener('click', (e) => {
        e.preventDefault();
        targetForm = button.closest('form');
        targetUrl = targetForm ? null : button.getAttribute('href');
        if (nameEl) nameEl.textContent = button.getAttribute('data-nome') || 'este registro';
        modal.show();
      });
    });

    confirmBtn?.addEventListener('click', () => {
      if (targetForm) {
        confirmBtn.classList.add('is-loading');
        // requestSubmit dispara validação/eventos; fallback para submit()
        if (targetForm.requestSubmit) targetForm.requestSubmit();
        else targetForm.submit();
      } else if (targetUrl) {
        confirmBtn.classList.add('is-loading');
        window.location.href = targetUrl;
      }
    });
  }

  /* ------------------------------------------------------------------------
     7. COPIAR PARA A ÁREA DE TRANSFERÊNCIA
        input[data-path]                     → recebe origin + path
        .btn-copiar-link / .btn-copiar-modal → copia o input data-target
        [data-copy-text="..."]               → copia o texto informado
     ------------------------------------------------------------------------ */
  FindLog.copy = async function (text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (_) {
      // Fallback para contextos sem Clipboard API (http, navegadores antigos)
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      let ok = false;
      try {
        ok = document.execCommand('copy');
      } catch (_) {
        ok = false;
      }
      ta.remove();
      return ok;
    }
  };

  function flashCopied(btn) {
    if (btn.dataset.flCopying) return;
    btn.dataset.flCopying = '1';
    // Guarda os nós originais (sem serializar/reinterpretar HTML)
    const original = Array.from(btn.childNodes);
    const compact = btn.classList.contains('btn-icon');
    const hadPrimary = btn.classList.contains('btn-primary-custom') || btn.classList.contains('btn-primary');

    btn.replaceChildren(FindLog.icon('bi-check-lg'), ...(compact ? [] : [' Copiado!']));
    btn.classList.remove('btn-primary-custom', 'btn-primary');
    btn.classList.add('btn-success');
    if (compact) FindLog.toast('Copiado para a área de transferência.', 'success');

    setTimeout(() => {
      btn.replaceChildren(...original);
      btn.classList.remove('btn-success');
      if (hadPrimary) btn.classList.add('btn-primary');
      delete btn.dataset.flCopying;
    }, 2000);
  }

  function initCopy() {
    $$('input[data-path]').forEach((input) => {
      input.value = window.location.origin + input.getAttribute('data-path');
    });

    document.addEventListener('click', async (e) => {
      const btn = e.target.closest('.btn-copiar-link, .btn-copiar-modal, [data-copy-text]');
      if (!btn) return;

      let text = btn.getAttribute('data-copy-text');
      if (text == null) {
        const input = document.getElementById(btn.getAttribute('data-target'));
        if (!input) return;
        input.select();
        text = input.value;
      }

      if (await FindLog.copy(text)) flashCopied(btn);
      else FindLog.toast('Não foi possível copiar. Copie manualmente.', 'warning');
    });
  }

  /* ------------------------------------------------------------------------
     8. MODAIS DE STATUS (ativar/desativar usuário ou sala; excluir sala)
        Preenchidos a partir dos data-* do botão que abriu o modal.
     ------------------------------------------------------------------------ */
  const STATUS_MODAIS = {
    usuario: {
      modal: 'modalStatusUsuario',
      prefix: 'modalStatusUsuario',
      form: 'formStatusUsuario',
      confirm: 'btnConfirmarStatusUsuario',
      nameAttr: 'data-usuario-nome',
      infoAttr: 'data-usuario-info',
      infoId: 'modalStatusUsuarioInfo',
      fallbackName: 'Membro',
      ativar: {
        titulo: 'Aprovar / Ativar Acesso',
        icone: 'bi bi-person-check-fill fs-5 text-success',
        descricao: 'Deseja aprovar e liberar o acesso deste membro ao sistema?',
        aviso: 'O membro poderá realizar login imediatamente após a confirmação.',
        botao: 'Sim, ativar acesso',
        botaoIcone: 'bi-check-circle-fill',
      },
      desativar: {
        titulo: 'Desativar Acesso',
        icone: 'bi bi-person-x-fill fs-5 text-warning',
        descricao: 'Deseja realmente suspender o acesso deste membro?',
        aviso: 'O histórico de registros e reivindicações será mantido, mas o login ficará bloqueado.',
        botao: 'Sim, desativar',
        botaoIcone: 'bi-slash-circle',
      },
    },
    sala: {
      modal: 'modalStatusSala',
      prefix: 'modalStatusSala',
      form: 'formStatusSala',
      confirm: 'btnConfirmarStatusSala',
      nameAttr: 'data-sala-nome',
      infoAttr: 'data-sala-local',
      infoId: 'modalStatusSalaLocal',
      fallbackName: 'Sala',
      ativar: {
        titulo: 'Reativar Sala',
        icone: 'bi bi-check-circle-fill fs-5 text-success',
        descricao: 'Deseja reativar este ambiente para uso operacional na unidade?',
        aviso: 'A sala voltará a ficar disponível para registro e guarda de itens.',
        botao: 'Sim, reativar',
        botaoIcone: 'bi-check-circle-fill',
      },
      desativar: {
        titulo: 'Desativar Sala',
        icone: 'bi bi-slash-circle-fill fs-5 text-warning',
        descricao: 'Deseja realmente desativar esta sala temporariamente?',
        aviso: 'O histórico permanece preservado, mas a sala não aparecerá nos formulários de novos itens.',
        botao: 'Sim, desativar',
        botaoIcone: 'bi-slash-circle',
      },
    },
  };

  /** Monta "<i class=...></i> texto" sem usar innerHTML com dados dinâmicos. */
  function setIconText(el, iconClass, text) {
    el.textContent = '';
    const i = document.createElement('i');
    i.className = iconClass;
    i.setAttribute('aria-hidden', 'true');
    el.append(i, ' ', text);
  }

  function initStatusModals() {
    Object.values(STATUS_MODAIS).forEach((cfg) => {
      const modalEl = document.getElementById(cfg.modal);
      if (!modalEl) return;

      modalEl.addEventListener('show.bs.modal', (event) => {
        const trigger = event.relatedTarget;
        if (!trigger) return;

        const ativar = trigger.getAttribute('data-action') === 'ativar';
        const txt = ativar ? cfg.ativar : cfg.desativar;
        const tone = ativar ? 'text-success' : 'text-warning-emphasis';
        const byId = (suffix) => document.getElementById(cfg.prefix + suffix);

        byId('Nome').textContent = trigger.getAttribute(cfg.nameAttr) || cfg.fallbackName;
        document.getElementById(cfg.infoId).textContent = trigger.getAttribute(cfg.infoAttr) || '';
        document.getElementById(cfg.form).setAttribute('action', trigger.getAttribute('data-url'));

        const titulo = byId('Titulo');
        titulo.textContent = txt.titulo;
        titulo.parentElement.className = `modal-title fs-5 d-flex align-items-center gap-2 ${tone}`;
        byId('Icon').className = txt.icone;
        byId('Descricao').textContent = txt.descricao;
        setIconText(byId('Aviso'), `bi bi-info-circle ${tone} me-1`, txt.aviso);

        const btn = document.getElementById(cfg.confirm);
        btn.className = ativar ? 'btn btn-success' : 'btn btn-warning text-dark fw-semibold';
        setIconText(btn, `bi ${txt.botaoIcone} me-1`, txt.botao);
      });
    });

    // Exclusão permanente de sala
    const excluirSala = document.getElementById('modalExcluirSala');
    excluirSala?.addEventListener('show.bs.modal', (event) => {
      const trigger = event.relatedTarget;
      if (!trigger) return;
      document.getElementById('modalExcluirSalaNome').textContent = trigger.getAttribute('data-sala-nome') || 'Sala';
      document.getElementById('modalExcluirSalaLocal').textContent = trigger.getAttribute('data-sala-local') || '';
      document.getElementById('formExcluirSala').setAttribute('action', trigger.getAttribute('data-url'));
    });
  }

  /* ------------------------------------------------------------------------
     9. UTILITÁRIOS COMPARTILHADOS COM pages.js
     ------------------------------------------------------------------------ */

  /**
   * Cria um elemento sem innerHTML (seguro contra XSS).
   * FindLog.el('a', { class: 'btn', href: '/x', 'aria-label': 'y' }, [filho, 'texto'])
   */
  FindLog.el = function (tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    Object.entries(attrs).forEach(([k, v]) => {
      if (v == null || v === false) return;
      if (k === 'class') node.className = v;
      else if (k === 'text') node.textContent = v;
      else node.setAttribute(k, v === true ? '' : v);
    });
    (Array.isArray(children) ? children : [children]).forEach((c) => {
      if (c == null || c === false) return;
      node.append(c instanceof Node ? c : document.createTextNode(String(c)));
    });
    return node;
  };

  /** Ícone Bootstrap decorativo. */
  FindLog.icon = (cls) => FindLog.el('i', { class: `bi ${cls}`, 'aria-hidden': 'true' });

  /** Aceita apenas URLs relativas ou http(s). */
  FindLog.isSafeUrl = (url) =>
    typeof url === 'string' && /^(\/(?!\/)|https?:\/\/)/i.test(url.trim());

  /** Observa um sentinela e chama `load` quando ele entra na tela. */
  FindLog.infiniteScroll = function (sentinel, load) {
    if (!sentinel || !('IntersectionObserver' in window)) return null;
    const io = new IntersectionObserver((entries) => {
      if (entries[0].isIntersecting) load();
    }, { rootMargin: '300px 0px' });
    io.observe(sentinel);
    return io;
  };

  /**
   * Pré-visualização de imagem em <input type="file">.
   *   data-image-preview="#img"      <img> que recebe a prévia (obrigatório)
   *   data-image-fallback="#el"      elemento exibido quando não há imagem
   *   data-image-name="#el"          recebe o nome do arquivo escolhido
   *   data-image-error="#el"         recebe mensagens de validação
   *   data-image-box="#el"           recebe a classe .has-preview
   * Checkbox de remoção: <input type="checkbox" data-image-clear="#id_input">
   * Tipos aceitos: lidos do atributo accept (padrão: jpg, png, webp).
   */
  function initImagePreviews() {
    $$('input[type="file"][data-image-preview]').forEach((input) => {
      const pick = (attr) => {
        const sel = input.getAttribute(attr);
        return sel ? $(sel) : null;
      };
      const img = pick('data-image-preview');
      const fallback = pick('data-image-fallback');
      const nameEl = pick('data-image-name');
      const errorEl = pick('data-image-error');
      const box = pick('data-image-box');
      const clear = $(`[data-image-clear="#${input.id}"]`);
      const original = img?.getAttribute('src') || '';
      const accepted = (input.getAttribute('accept') || 'image/jpeg,image/png,image/webp')
        .split(',').map((s) => s.trim()).filter(Boolean);
      let objectUrl = null;

      const show = (src) => {
        if (img) {
          if (src) img.src = src;
          else img.removeAttribute('src');
          img.classList.toggle('d-none', !src);
        }
        fallback?.classList.toggle('d-none', Boolean(src));
        box?.classList.toggle('has-preview', Boolean(src));
      };
      const setError = (msg) => {
        if (errorEl) {
          errorEl.textContent = msg || '';
          errorEl.classList.toggle('d-none', !msg);
        }
        markInvalid(input, Boolean(msg));
      };
      const setName = (name) => {
        if (nameEl) {
          nameEl.textContent = name || '';
          nameEl.classList.toggle('d-none', !name);
        }
      };
      const revoke = () => {
        if (objectUrl) URL.revokeObjectURL(objectUrl);
        objectUrl = null;
      };
      const isAccepted = (file) =>
        accepted.some((t) =>
          t === 'image/*' ? file.type.startsWith('image/')
            : t.startsWith('.') ? file.name.toLowerCase().endsWith(t)
            : file.type === t
        );

      input.addEventListener('change', () => {
        setError('');
        const file = input.files && input.files[0];
        revoke();

        if (!file) {
          setName('');
          show(clear?.checked ? '' : original);
          return;
        }
        if (!isAccepted(file)) {
          input.value = '';
          setName('');
          show(original);
          setError('Formato inválido. Selecione uma imagem JPG, PNG ou WEBP.');
          return;
        }
        if (clear) clear.checked = false;
        objectUrl = URL.createObjectURL(file);
        show(objectUrl);
        setName(file.name);
      });

      clear?.addEventListener('change', () => {
        setError('');
        if (clear.checked) {
          input.value = '';
          revoke();
          setName('');
          show('');
        } else {
          show(original);
        }
      });
    });
  }

  /**
   * Checklist de requisitos de senha em tempo real.
   *   <ul data-pwd-rules data-pwd-input="id_nova" data-pwd-confirm="id_confirmacao">
   *     <li data-pwd-rule="min-length|not-numeric|match"><i class="bi bi-circle"></i> …</li>
   */
  function initPasswordRules() {
    $$('[data-pwd-rules]').forEach((box) => {
      const pwd = document.getElementById(box.dataset.pwdInput);
      const confirm = document.getElementById(box.dataset.pwdConfirm);
      if (!pwd) return;

      const ICON = { valid: 'bi-check-circle-fill', invalid: 'bi-x-circle-fill', neutral: 'bi-circle' };
      const set = (rule, state) => {
        const li = box.querySelector(`[data-pwd-rule="${rule}"]`);
        if (!li) return;
        li.classList.remove('is-valid', 'is-invalid');
        if (state !== 'neutral') li.classList.add(`is-${state}`);
        const i = li.querySelector('i');
        if (i) i.className = `bi ${ICON[state]}`;
      };

      const update = () => {
        const a = pwd.value;
        const b = confirm ? confirm.value : '';
        set('min-length', !a ? 'neutral' : a.length >= 8 ? 'valid' : 'invalid');
        set('not-numeric', !a ? 'neutral' : /^\d+$/.test(a) ? 'invalid' : 'valid');
        set('match', !b ? 'neutral' : a && a === b ? 'valid' : 'invalid');
      };

      pwd.addEventListener('input', update);
      confirm?.addEventListener('input', update);
      update();
    });
  }

  /** <select data-autosubmit> envia o próprio formulário ao mudar (substitui onchange inline). */
  function initAutoSubmit() {
    document.addEventListener('change', (event) => {
      const el = event.target.closest('[data-autosubmit]');
      if (!el || !el.form) return;
      if (el.form.requestSubmit) el.form.requestSubmit();
      else el.form.submit();
    });
  }

  /** Botões [data-fl-back] voltam no histórico (fallback: página inicial). */
  function initBackButtons() {
    $$('[data-fl-back]').forEach((btn) =>
      btn.addEventListener('click', () => {
        if (window.history.length > 1) window.history.back();
        else window.location.href = '/';
      })
    );
  }

  /* ------------------------------------------------------------------------
     10. INICIALIZAÇÃO
     ------------------------------------------------------------------------ */
  function runPageModule() {
    const page = document.body.dataset.page;
    if (page && typeof FindLog.pages[page] === 'function') {
      try {
        FindLog.pages[page]();
      } catch (err) {
        console.error(`[FindLog] erro no módulo da página "${page}":`, err);
      }
    }
  }

  function init() {
    [
      initToasts,
      initDrawer,
      initHeaderSearch,
      initFormatters,
      initPasswordToggles,
      initForms,
      initDeleteConfirm,
      initCopy,
      initStatusModals,
      initBackButtons,
      initImagePreviews,
      initPasswordRules,
      initAutoSubmit,
    ].forEach((fn) => {
      try {
        fn();
      } catch (err) {
        console.error('[FindLog] falha ao inicializar módulo:', fn.name, err);
      }
    });
    runPageModule();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
