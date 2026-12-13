# qute-translate-popup

![Demo](./demo.gif)

[userscript](https://github.com/qutebrowser/qutebrowser/blob/master/doc/userscripts.asciidoc) for [qutebrowser](https://github.com/qutebrowser/qutebrowser) that translates the current page or selected text using [Google Translate](https://translate.google.com/) or [LibreTranslate](https://github.com/LibreTranslate/LibreTranslate) and shows the result in a popup.

Requires Python 3 and [requests](https://requests.readthedocs.io/).

## Installation

Copy `qute-translate-popup` to qutebrowser's userscripts directory (for example `~/.config/qutebrowser/userscripts` or `~/.local/share/qutebrowser/userscripts`) and make it executable:

```bash
chmod +x ~/.config/qutebrowser/userscripts/qute-translate-popup
```

If you rename it to `translate`, adjust the commands below accordingly.

## Usage

### Translate page

To translate the current page:

```text
spawn --userscript qute-translate-popup --url
```

You can specify the target language. For example, to translate to Georgian:

```text
spawn --userscript qute-translate-popup --target_lang ka
```

`--url` uses the Google Translate website translator and only works with the default `google` provider.

### Translate selected text

This translates the selection and shows a popup in the top-right corner. Drag the title bar to move it, drag a corner to resize it, or use the Copy button. Click outside the popup to dismiss it.

```text
spawn --userscript qute-translate-popup
```

The selected text is sent to the configured translation provider.

### In hint mode

The userscript can also be used in hint mode:

```text
hint links userscript qute-translate-popup
```

### Providers and options

Google Translate is the default provider:

```text
spawn --userscript qute-translate-popup --provider google
```

LibreTranslate usually requires an API key:

```text
spawn --userscript qute-translate-popup --provider libretranslate --libretranslate_url https://libretranslate.com --libretranslate_key YOUR_KEY
```

The HTTP timeout defaults to 5 seconds and can be changed with `--timeout`:

```text
spawn --userscript qute-translate-popup --timeout 10
```

## Key-bindings

```python
config.bind('tt', 'spawn --userscript qute-translate-popup')
```

## NixOS

You can use a nix-shell shebang for Python dependency management:

```bash
#! /usr/bin/env nix-shell
#! nix-shell -i python3 -p python3Packages.requests
```

## Development

Run the regression tests:

```bash
python3 -m unittest discover -s tests -v
```

## Alternatives

Check out [Qute-Translate](https://github.com/AckslD/Qute-Translate/)!

## License

This project is distributed under the GNU General Public License v3.0 or later. See the LICENSE file for details.
