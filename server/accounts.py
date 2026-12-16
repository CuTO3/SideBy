import hashlib
def digest(p,s):
    return hashlib.pbkdf2_hmac("sha256",p.encode(),bytes.fromhex(s),600000).hex()
