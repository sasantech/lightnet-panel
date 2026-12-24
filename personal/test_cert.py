"""Ephemeral loopback test certificate. Only run in the disposable test project."""
import datetime as dt
import ipaddress
import subprocess
import tempfile
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import ec

key=ec.generate_private_key(ec.SECP256R1())
name=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,"loopback")])
now=dt.datetime.now(dt.timezone.utc)
cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
      .serial_number(x509.random_serial_number()).not_valid_before(now-dt.timedelta(minutes=1))
      .not_valid_after(now+dt.timedelta(hours=1))
      .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),False)
      .sign(key,hashes.SHA256()))
with tempfile.TemporaryDirectory() as directory:
    p=Path(directory)
    (p/"privkey.pem").write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    (p/"fullchain.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    subprocess.run(["python","/config/publish.py",directory],check=True)
