import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "qute-translate-popup"
userscript = runpy.run_path(str(SCRIPT))


class PageTranslationURLTests(unittest.TestCase):
    def test_url_is_encoded_once_as_query_parameter(self):
        qute_url = "https://example.com/path?a=1&b=2"

        result = userscript["build_page_translation_url"](qute_url, "ru")

        params = urllib.parse.parse_qs(urllib.parse.urlparse(result).query)
        self.assertEqual(params["sl"], ["auto"])
        self.assertEqual(params["tl"], ["ru"])
        self.assertEqual(params["u"], [qute_url])
        self.assertNotIn("%253A", result)

    def test_already_encoded_qute_url_survives_round_trip(self):
        qute_url = "https://example.com/a%20b?x=1&y=2"

        result = userscript["build_page_translation_url"](qute_url, "ka")

        params = urllib.parse.parse_qs(urllib.parse.urlparse(result).query)
        self.assertEqual(params["u"], [qute_url])
        self.assertEqual(params["tl"], ["ka"])

    def test_target_language_cannot_inject_query_parameters(self):
        result = userscript["build_page_translation_url"](
            "https://example.com", "ru&u=https://evil.example"
        )

        params = urllib.parse.parse_qs(urllib.parse.urlparse(result).query)
        self.assertEqual(params["tl"], ["ru&u=https://evil.example"])
        self.assertEqual(params["u"], ["https://example.com"])


class MainURLTests(unittest.TestCase):
    def run_main(self, argv, env):
        with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
            fifo = Path(tmp) / "qute-fifo"
            full_env = {"QUTE_FIFO": str(fifo), **env}
            with (
                mock.patch.dict(os.environ, full_env, clear=True),
                mock.patch.object(sys, "argv", ["qute-translate-popup", *argv]),
            ):
                userscript["main"]()
            return fifo.read_text(encoding="utf-8")

    def test_url_mode_writes_single_encoded_open_command(self):
        qute_url = "https://example.com/path?a=1&b=2"

        output = self.run_main(["--url"], {"QUTE_URL": qute_url})

        self.assertTrue(
            output.startswith("open -t https://translate.google.com/translate?")
        )
        command_url = output.strip().split(" ", 2)[2]
        params = urllib.parse.parse_qs(urllib.parse.urlparse(command_url).query)
        self.assertEqual(params["u"], [qute_url])

    def test_url_mode_rejects_libretranslate(self):
        with self.assertRaises(SystemExit) as raised:
            self.run_main(
                ["--url", "--provider", "libretranslate"],
                {"QUTE_URL": "https://example.com"},
            )

        self.assertIn("only be used with the google provider", str(raised.exception))

    def test_url_mode_requires_qute_url(self):
        with self.assertRaises(SystemExit) as raised:
            self.run_main(["--url"], {})

        self.assertEqual(str(raised.exception), "No current URL")


class GoogleTranslateTests(unittest.TestCase):
    def test_returns_joined_translation_segments(self):
        response = mock.Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = [
            [["Привет", "Hello", None, None], [" мир", " world", None, None]]
        ]

        with mock.patch.object(
            userscript["requests"], "get", return_value=response
        ) as get:
            result = userscript["translate_google"]("Hello world", "ru", timeout=7)

        self.assertEqual(result, "Привет мир")
        get.assert_called_once_with(
            "https://translate.googleapis.com/translate_a/single",
            params={
                "client": "gtx",
                "sl": "auto",
                "tl": "ru",
                "dt": "t",
                "q": "Hello world",
            },
            timeout=7,
        )

    def test_http_error_does_not_leak_selected_text(self):
        response = mock.Mock()
        error = userscript["requests"].HTTPError("request failed")
        error.response = mock.Mock(status_code=429)
        response.raise_for_status.side_effect = error
        secret_text = "private selection"  # noqa: S105

        with (
            mock.patch.object(userscript["requests"], "get", return_value=response),
            self.assertRaises(userscript["TranslationError"]) as raised,
        ):
            userscript["translate_google"](secret_text, "ru")

        self.assertIn("429", str(raised.exception))
        self.assertNotIn(secret_text, str(raised.exception))

    def test_unexpected_response_raises_translation_error(self):
        response = mock.Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {}

        with (
            mock.patch.object(userscript["requests"], "get", return_value=response),
            self.assertRaises(userscript["TranslationError"]),
        ):
            userscript["translate_google"]("Hello", "ru")


class LibreTranslateTests(unittest.TestCase):
    def test_normalizes_url_and_returns_translation(self):
        response = mock.Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"translatedText": "Привет"}

        with mock.patch.object(
            userscript["requests"], "post", return_value=response
        ) as post:
            result = userscript["translate_libretranslate"](
                "Hello", "https://translate.example/", "key", "ru", timeout=3
            )

        self.assertEqual(result, "Привет")
        post.assert_called_once_with(
            "https://translate.example/translate",
            data={
                "q": "Hello",
                "source": "auto",
                "target": "ru",
                "api_key": "key",
            },
            timeout=3,
        )

    def test_http_error_contains_status_without_response_body(self):
        response = mock.Mock()
        error = userscript["requests"].HTTPError("request failed")
        error.response = mock.Mock(status_code=403)
        response.raise_for_status.side_effect = error

        with (
            mock.patch.object(userscript["requests"], "post", return_value=response),
            self.assertRaises(userscript["TranslationError"]) as raised,
        ):
            userscript["translate_libretranslate"](
                "Hello", "https://translate.example", "", "ru"
            )

        self.assertIn("403", str(raised.exception))


class ThemeTests(unittest.TestCase):
    def test_all_themes_have_the_same_keys(self):
        themes = userscript["THEMES"]
        expected_keys = set(next(iter(themes.values())))

        for name, theme in themes.items():
            with self.subTest(theme=name):
                self.assertEqual(set(theme), expected_keys)

    def test_selected_theme_is_embedded(self):
        code = userscript["build_popup_js"](
            urllib.parse.quote("Hello"),
            urllib.parse.quote("Google Translate"),
            theme="soft-blue",
        )

        self.assertIn('"background": "#f8fbff"', code)

    def test_unknown_theme_is_rejected(self):
        with self.assertRaises(ValueError):
            userscript["build_popup_js"](
                urllib.parse.quote("Hello"),
                urllib.parse.quote("Google Translate"),
                theme="unknown",
            )


class PopupJSTests(unittest.TestCase):
    def test_payload_is_percent_encoded(self):
        payload = "'); document.body.innerHTML = 'pwned'; //\n\" onmouseover=\"x"
        provider = "Google Translate"

        code = userscript["build_popup_js"](
            urllib.parse.quote(payload), urllib.parse.quote(provider)
        )

        self.assertIn(urllib.parse.quote(payload), code)
        self.assertNotIn(payload, code)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_single_line_payload_is_valid_javascript(self):
        for theme in userscript["THEMES"]:
            with self.subTest(theme=theme):
                js_code = userscript["build_popup_js"](
                    urllib.parse.quote("Hello"),
                    urllib.parse.quote("Google Translate"),
                    theme=theme,
                ).replace("\n", " ")

                with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
                    script = Path(tmp) / "popup.js"
                    script.write_text(js_code, encoding="utf-8")
                    result = subprocess.run(  # noqa: S603
                        [shutil.which("node"), "--check", str(script)],
                        capture_output=True,
                        text=True,
                        check=False,
                    )

                self.assertEqual(result.returncode, 0, result.stderr)

    def test_main_writes_single_line_jseval_command(self):
        with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
            fifo = Path(tmp) / "qute-fifo"
            env = {
                "QUTE_FIFO": str(fifo),
                "QUTE_SELECTED_TEXT": "Hello\nworld",
            }
            with (
                mock.patch.dict(os.environ, env, clear=True),
                mock.patch.object(userscript["sys"], "argv", ["qute-translate-popup"]),
                mock.patch.object(
                    userscript["requests"],
                    "get",
                    return_value=self.google_response("Привет\nмир"),  # noqa: RUF001
                ),
            ):
                userscript["main"]()
            output = fifo.read_text(encoding="utf-8")

        self.assertTrue(output.startswith("jseval -q "))
        self.assertEqual(output.count("\n"), 1)

    def test_main_uses_selected_theme(self):
        with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
            fifo = Path(tmp) / "qute-fifo"
            env = {
                "QUTE_FIFO": str(fifo),
                "QUTE_SELECTED_TEXT": "Hello",
            }
            with (
                mock.patch.dict(os.environ, env, clear=True),
                mock.patch.object(
                    userscript["sys"],
                    "argv",
                    ["qute-translate-popup", "--theme", "soft-blue"],
                ),
                mock.patch.object(
                    userscript["requests"],
                    "get",
                    return_value=self.google_response("Привет"),
                ),
            ):
                userscript["main"]()
            output = fifo.read_text(encoding="utf-8")

        self.assertIn('"background": "#f8fbff"', output)

    @staticmethod
    def google_response(text):
        response = mock.Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = [[[text, "source", None, None]]]
        return response


if __name__ == "__main__":
    unittest.main()
