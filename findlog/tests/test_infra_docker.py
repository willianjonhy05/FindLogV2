import os
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.test import SimpleTestCase


class DockerInfraTestCase(SimpleTestCase):
    def setUp(self):
        self.base_dir = Path(settings.BASE_DIR)

    def test_dockerfile_multistage_non_root_collectstatic_gunicorn(self):
        dockerfile = (self.base_dir / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("AS builder", dockerfile)
        self.assertIn("AS runtime", dockerfile)
        self.assertIn("collectstatic --noinput", dockerfile)
        self.assertIn("USER findlog", dockerfile)
        self.assertIn("gunicorn setup.wsgi:application", dockerfile)

    def test_docker_compose_servicos_volumes_e_portas(self):
        compose = (self.base_dir / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("postgres:16", compose)
        self.assertIn("postgres_data:/var/lib/postgresql/data", compose)
        self.assertIn("media_data:/app/media", compose)
        self.assertIn("static_data:/app/staticfiles", compose)
        self.assertIn("80:80", compose)
        self.assertIn("443:443", compose)
        self.assertIn("./deploy/nginx/findlog.conf:/etc/nginx/conf.d/default.conf:ro", compose)

    def test_nginx_conf_upload_cache_e_bloqueio_scripts_media(self):
        nginx_conf = (self.base_dir / "deploy" / "nginx" / "findlog.conf").read_text(
            encoding="utf-8"
        )
        self.assertIn("client_max_body_size", nginx_conf)
        self.assertIn("location /static/", nginx_conf)
        self.assertIn("location /media/", nginx_conf)
        self.assertIn("deny all;", nginx_conf)
        self.assertIn("X-Forwarded-Proto", nginx_conf)

    def test_backup_script_postgres_media_e_criptografia(self):
        backup_sh = (self.base_dir / "deploy" / "backup.sh").read_text(encoding="utf-8")
        self.assertIn("pg_dump", backup_sh)
        self.assertIn("tar -czf", backup_sh)
        self.assertIn("openssl enc -aes-256-cbc", backup_sh)

    def test_documentacao_readme_e_prd_atualizados(self):
        readme = (self.base_dir / "README.md").read_text(encoding="utf-8")
        self.assertIn("docker compose up -d --build", readme)
        self.assertIn("deploy/backup.sh", readme)

        prd = (self.base_dir / "PRD.md").read_text(encoding="utf-8")
        self.assertIn("findlog/services/", prd)
        self.assertIn("vitrine/<slug_instituicao>/", prd)
        self.assertIn("HistoricoMovimentacaoItem", prd)
        self.assertIn("docker-compose.yml", prd)
        self.assertNotIn("RF-08: API REST de Autenticação JWT", prd)

    def test_env_example_possui_variaveis_postgres_e_docker(self):
        env_example = (self.base_dir / ".env.example").read_text(encoding="utf-8")
        for key in (
            "SECRET_KEY=",
            "DEBUG=",
            "DB_ENGINE=django.db.backends.postgresql",
            "POSTGRES_DB=",
            "POSTGRES_USER=",
            "POSTGRES_PASSWORD=",
            "BACKUP_ENCRYPTION_KEY=",
        ):
            self.assertIn(key, env_example)

    def test_setup_settings_suporta_postgresql_via_env_quando_nao_esta_em_test(self):
        settings_code = (self.base_dir / "setup" / "settings.py").read_text(encoding="utf-8")
        self.assertIn('os.getenv("DB_ENGINE")', settings_code)
        self.assertIn('os.getenv("DB_HOST", "localhost")', settings_code)
