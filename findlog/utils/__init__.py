from .auth import (  # noqa: F401
    _obter_instituicao_do_servidor,
    _obter_instituicao_por_token,
    _obter_instituicao_servidor,
    _obter_perfil_servidor,
    redirecionar_por_perfil,
    verificar_acesso_admin,
)
from .formatters import (  # noqa: F401
    apenas_digitos,
    formatar_cnpj,
    formatar_cpf,
    formatar_telefone,
    gerar_qrcode_base64,
    gerar_slug_unico,
    remover_acentos,
)
from .http import (  # noqa: F401
    _paginar_queryset,
    exibir_erros_formulario,
    extrair_mensagem_validacao,
    higienizar_dados_post,
    obter_ip_usuario,
    paginar_queryset,
    redirecionar_origem,
)
from .rate_limit import (  # noqa: F401
    _montar_chave_rate_limit,
    limpar_rate_limit,
    registrar_tentativa_rate_limit,
    verificar_rate_limit,
)
from .security import (  # noqa: F401
    gerar_codigo_aleatorio,
    gerar_senha_provisoria,
)
from .validators import (  # noqa: F401
    validar_cnpj,
    validar_cpf,
)

# ==============================================================================
# COMPATIBILIDADE RETROATIVA COM MIGRAÇÕES E TESTES LEGADOS
# (Implementações reais residem em findlog.services.*)
# ==============================================================================

from ..services.item_service import (  # noqa: E402, F401
    EXTENSOES_IMAGEM_PERMITIDAS,
    FORMATOS_IMAGEM_PERMITIDOS,
    TAMANHO_MAXIMO_IMAGEM_BYTES,
    filtrar_itens_feed,
    processar_imagem_item_webp,
    remover_exif_imagem as _remover_exif_imagem,
    serializar_item_feed as _serializar_item_feed,
    serializar_item_vitrine_publica as _serializar_item_vitrine_publica,
    validar_imagem_upload,
)
from ..services.perfil_service import (  # noqa: E402, F401
    atualizar_sessao_perfil,
    obter_instituicao_ativa,
)