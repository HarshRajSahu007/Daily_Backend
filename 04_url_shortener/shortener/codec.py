ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"

# Base62 encoding and decoding functions for URL shortening
# with 7 characters we can get 7 ** 62 = 3.5 trillion codes
BASE = len(ALPHABET)

_INDEX = {ch: i for i ,ch in enumerate(ALPHABET)}


def encode(n: int) -> str: # 125 -> 21 
    if n < 0:
        raise ValueError("n must be non-negative")
    if n == 0:
        return ALPHABET[0]
    result = []
    while n:
        n, rem = divmod(n, BASE)
        result.append(ALPHABET[rem])
    return "".join(reversed(result))

def decode(code: str) -> int: # 21 -> 125
    if not code:
        raise ValueError("code must be non-empty")
    result = 0
    for ch in code:
        if ch not in _INDEX:
            raise ValueError(f"Invalid character '{ch}' in code")
        result = result * BASE + _INDEX[ch]
    return result