# Security

## Report a problem

Please do not post security problems in a public issue. Use **Report a vulnerability** on this repository's **Security** tab. If that button is missing, open an issue that only asks for a private contact, without details.

Only the latest version gets fixes.

## Run it safely

- Keep the app on your home network or a VPN. Do not open its port to the internet.
- Use a long password that you use nowhere else.
- Put it behind an HTTPS proxy if other people use your network, because the password is otherwise sent without encryption.
- Keep `.env` private and never commit it. If a key leaks, make a new one and delete the old one.
- Update now and then. See the README.

## What the app does to protect you

- Ten wrong passwords from one address block that address for five minutes. Behind a proxy, all visitors share one address, so they are blocked together.
- The container runs as a normal user with a read-only file system, no extra privileges, and limits on memory, processes and logs.
- Mail is opened read-only. Mail and feed text is always shown as plain text.
- Pages load nothing from other websites and cannot be put inside another site's frame.
- Each change is tested, and its packages are checked for known security problems.
