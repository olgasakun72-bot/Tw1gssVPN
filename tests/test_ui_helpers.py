import errno
import ssl
import unittest

from ui_helpers import brave_command, check_error_message, start_error_message


class PresentationTests(unittest.TestCase):
    def test_brave_command_uses_validated_active_port(self):
        command = brave_command('1082')
        self.assertIn('socks5://127.0.0.1:1082', command)
        self.assertIn('Tw1gss-Brave-1082', command)
        self.assertIn('--disable-quic', command)
        with self.assertRaises(ValueError):
            brave_command('1082 & calc')

    def test_occupied_port_has_actionable_message(self):
        message = start_error_message(OSError(errno.EADDRINUSE, 'busy'), 1082)
        self.assertIn('1082', message)
        self.assertIn('занят', message)
        self.assertIn('другой порт', message)

    def test_certificate_error_keeps_verification_and_explains(self):
        message = check_error_message(ssl.SSLCertVerificationError('bad certificate'))
        self.assertIn('сертификат', message)
        self.assertIn('Не отключайте', message)
        self.assertIn('bad certificate', message)


if __name__ == '__main__':
    unittest.main()
