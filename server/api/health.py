import ssl
import urllib.request

with urllib.request.urlopen(
    "https://127.0.0.1:8443/health",
    timeout=3,
    context=ssl.create_default_context(cafile="/run/secrets/tls_cert"),
):
    pass
