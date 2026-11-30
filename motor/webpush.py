"""Envío de avisos (Web Push) sin librerías extra: cifrado aes128gcm (RFC 8291) y firma VAPID (RFC 8292)."""
import base64
import json
import os
import struct
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def b64u_dec(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def generar_llaves():
    priv = ec.generate_private_key(ec.SECP256R1())
    pub = priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return {'publica': b64u(pub), 'privada': b64u(priv.private_numbers().private_value.to_bytes(32, 'big'))}


def _privada(privada_b64):
    return ec.derive_private_key(int.from_bytes(b64u_dec(privada_b64), 'big'), ec.SECP256R1())


def _hkdf(salt, ikm, info, largo):
    return HKDF(algorithm=hashes.SHA256(), length=largo, salt=salt, info=info).derive(ikm)


def cifrar(p256dh_b64, auth_b64, mensaje: bytes, salt=None, efimera=None):
    ua_pub = b64u_dec(p256dh_b64)
    auth = b64u_dec(auth_b64)
    efimera = efimera or ec.generate_private_key(ec.SECP256R1())
    as_pub = efimera.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    compartido = efimera.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub))
    ikm = _hkdf(auth, compartido, b'WebPush: info\x00' + ua_pub + as_pub, 32)
    salt = salt or os.urandom(16)
    cek = _hkdf(salt, ikm, b'Content-Encoding: aes128gcm\x00', 16)
    nonce = _hkdf(salt, ikm, b'Content-Encoding: nonce\x00', 12)
    cifrado = AESGCM(cek).encrypt(nonce, mensaje + b'\x02', None)
    return salt + struct.pack('!IB', 4096, len(as_pub)) + as_pub + cifrado


def crear_jwt(endpoint, privada_b64, sujeto):
    u = urlparse(endpoint)
    cab = b64u(json.dumps({'typ': 'JWT', 'alg': 'ES256'}, separators=(',', ':')).encode())
    cuerpo = b64u(json.dumps({'aud': f'{u.scheme}://{u.netloc}', 'exp': int(time.time()) + 12 * 3600, 'sub': sujeto}, separators=(',', ':')).encode())
    firma_der = _privada(privada_b64).sign(f'{cab}.{cuerpo}'.encode(), ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(firma_der)
    return f'{cab}.{cuerpo}.{b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))}'


def enviar(endpoint, p256dh, auth, datos: dict, publica, privada, sujeto, ttl=3600):
    """Devuelve el código HTTP de respuesta del servicio de avisos (201 = enviado; 404/410 = suscripción vencida)."""
    cuerpo = cifrar(p256dh, auth, json.dumps(datos).encode())
    req = urllib.request.Request(endpoint, data=cuerpo, method='POST', headers={
        'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream', 'TTL': str(ttl), 'Urgency': 'high',
        'Authorization': f'vapid t={crear_jwt(endpoint, privada, sujeto)}, k={publica}',
    })
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
