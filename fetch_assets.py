"""Install integrity-checked browser and country assets at image build time."""
import base64
import hashlib
import io
from pathlib import Path
import tarfile
import requests


def install(package, version, checksum, files):
    name = package.split("/")[-1]
    url = f"https://registry.npmjs.org/{package}/-/{name}-{version}.tgz"
    response = requests.get(url,timeout=45)
    response.raise_for_status()
    if hashlib.sha512(response.content).digest() != base64.b64decode(checksum):
        raise ValueError(package)
    with tarfile.open(fileobj=io.BytesIO(response.content)) as bundle:
        for path in files:
            dest = name+".LICENSE" if path.endswith("LICENSE") else Path(path).name
            Path("/opt/vendor",dest).write_bytes(bundle.extractfile("package/"+path).read())


if __name__ == "__main__":
    Path("/opt/vendor").mkdir(exist_ok=True)
    install("@xterm/xterm","6.0.0","TQwDdQGtwwDt+2cgKDLn0IRaSxYu1tSUjgKarSDkUM0ZNiSRXFpjxEsvc/Zgc5kq5omJ+V0a8/kIM2WD3sMOYg==",["css/xterm.css","lib/xterm.js","LICENSE"])
    install("@xterm/addon-fit","0.11.0","jYcgT6xtVYhnhgxh3QgYDnnNMYTcf8ElbxxFzX0IZo+vabQqSPAjC3c1wJrKB5E19VwQei89QCiZZP86DCPF7g==",["lib/addon-fit.js","LICENSE"])
    install("@ip-location-db/dbip-country-mmdb","2.3.2026060120","ExGlQdss5vLp9o8crVWpYmrUfarKWiO5yzGR+j/WP3jdgQ8GcYRVF9xUS/NGiV+PE12XN19scAFJZ3wd3n4j8g==",["dbip-country.mmdb","DBIP-LICENSE"])
