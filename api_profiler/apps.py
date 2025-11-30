from django.apps import AppConfig


class ProfilerConfig(AppConfig):
    name = "api_profiler"
    verbose_name = "API Profiler"

    def ready(self):
        """Apply SQL connection patching after all apps are loaded."""
        print("Applying SQL patching...")
        from api_profiler.logging.log_sql import patch_all_connections

        patch_all_connections()
