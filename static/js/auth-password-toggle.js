document.addEventListener('DOMContentLoaded', () => {
    // Alternância unificada de visibilidade de senhas (login, autocadastro e páginas internas)
    const toggles = document.querySelectorAll('.auth-password-toggle, .toggle-senha');

    toggles.forEach((toggle) => {
        toggle.addEventListener('click', () => {
            const targetId = toggle.getAttribute('data-target');
            let input = targetId ? document.getElementById(targetId) : null;

            if (!input) {
                const wrapper = toggle.closest('.password-container, .campo-senha, .auth-input-group');
                if (wrapper) {
                    input = wrapper.querySelector('input[type="password"], input[type="text"]');
                }
            }

            if (!input && toggle.id === 'toggleSenha') {
                input = document.getElementById('senha');
            }

            if (!input) return;

            const icon = toggle.querySelector('i');
            const mostrando = input.type === 'password';

            input.type = mostrando ? 'text' : 'password';

            if (icon) {
                icon.classList.toggle('bi-eye', !mostrando);
                icon.classList.toggle('bi-eye-slash', mostrando);
            }

            toggle.setAttribute('aria-label', mostrando ? 'Esconder senha' : 'Mostrar senha');
            toggle.setAttribute('aria-pressed', String(mostrando));
        });
    });
});
