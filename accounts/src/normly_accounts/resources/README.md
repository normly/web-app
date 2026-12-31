<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- Copyright (C) 2026 normly contributors -->

# Common passwords

`common_passwords.txt.gz` is the list that the password policy
(REQ-SEC-007) refuses. It contains one password per line, in Unicode NFC
and case-folded. It only has the entries of 12 to 128 characters, because
the length rule already refuses everything else.

## Source

The list is derived from [SecLists](https://github.com/danielmiessler/SecLists)
at commit `16f750cd4548d4508bab061f474cda9a63da00f6`. These are the input
files and their SHA-256 sums:

| File | SHA-256 |
| --- | --- |
| `Passwords/Common-Credentials/xato-net-10-million-passwords-1000000.txt` | `424a3e03a17df0a2bc2b3ca749d81b04e79d59cb7aeec8876a5a3f308d0caf51` |
| `Passwords/Common-Credentials/100k-most-used-passwords-NCSC.txt` | `c2e5696882c603b76bb67a47ee970897e5a76fc4c3f5547abe3d0ca340c576e0` |
| First 100,000 lines of `Passwords/Common-Credentials/Language-Specific/German_common-password-list-top-1000000.txt` | `c511d328a9e48eb8d5d5602af2e1eb9010c8c974d51e7b15acd105fd7326b01d` |

To rebuild the list, run
[`accounts/scripts/build_common_passwords.py`](../../../scripts/build_common_passwords.py)
on these files. The script documents the filter. You fetch the files at
development time. accounts never fetches anything at runtime.

## License

SecLists is distributed under the MIT License:

```text
MIT License

Copyright (c) 2018 Daniel Miessler

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
