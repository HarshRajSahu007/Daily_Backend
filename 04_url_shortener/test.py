import unittest

from shortener.service import URLShortener


class URLShortenerTests(unittest.TestCase):
    def test_shorten_and_resolve(self):
        service = URLShortener()
        link = service.shorten("https://example.com", "owner")

        self.assertIsNone(link.expired_at)
        self.assertEqual(service.resolve(link.code), "https://example.com")


if __name__ == "__main__":
    unittest.main()