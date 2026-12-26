# The Morning Paper

A self-hosted web app that prints you a newspaper every morning, and again later in the day if you like. The front page is made from your unread mail, your news feeds, your calendar and the local weather.

![A sample issue in the light theme](docs/sample-light.png)

Everything in this picture is made up. See also the [dark](docs/sample-dark.png) and [salmon](docs/sample-salmon.png) looks.

## What it does

- Prints one to six issues a day at the times you choose, and keeps past issues in an archive. It starts with 8:30 AM, 2:00 PM and 9:00 PM.
- Shows the stocks you follow under the title, with prices from Yahoo Finance, CNBC or Finnhub.
- Puts the most important unread message at the top of the page.
- Lists more unread mail from the last two days, and leaves out receipts and order confirmations.
- Writes mail summaries in one of three ways: **no AI**, **Claude**, or a **free or other AI** service. You choose in the settings.
- Shows news from up to five RSS or Atom feeds that you add.
- Shows the weather for your ZIP or postal code.
- Lets you make it yours: five paper colors, four font styles, an Old English nameplate, any accent color and three text sizes. You can preview a look before you save it.
- Can also email you a copy. This is off until you turn it on.

Every part is optional except the password. If a source fails, the paper still prints and says what is missing.

## How it works

```mermaid
flowchart LR
  F[News feeds] --> E[Build the issue]
  W[Open-Meteo weather] --> E
  C[Calendar links] --> E
  M[Unread mail] --> R{Who writes?}
  R -->|No AI| E
  R -->|Claude or other AI| A[AI service] --> E
  E --> S[(Saved issue)]
  S --> P[Web page and archive]
  S -.->|optional| X[Email copy]
```

A clock inside the app checks every 30 seconds whether an issue is due. If the server was off at that time, the latest missed issue prints when it starts again.

If no new mail has arrived since the last issue, its mail page is used again and the AI is not asked. News, weather, calendar and stocks are still fetched, which costs no AI tokens.

## What you need

- A computer or server with [Docker](https://docs.docker.com/engine/install/) and Docker Compose.
- About 130 MB of memory (Compose limits it to 256 MB) and a few hundred MB of disk for the image. The processor is idle except for the few seconds it takes to print.

## Set it up

1. Download the project and go into its folder.

   ```sh
   git clone https://github.com/Joweeel/morning-paper.git
   cd morning-paper
   ```

2. Make your private settings file.

   ```sh
   cp .env.example .env
   chmod 600 .env
   ```

3. Open `.env` in a text editor and set `PAPER_PASSWORD` to at least 8 characters. The app will not start without it. Fill in the other lines you want; the next section explains them.

4. Start the app.

   ```sh
   docker compose up -d
   ```

   This downloads a ready-made image for PCs and for 64-bit ARM boards such as the Raspberry Pi. To build it yourself instead, run `docker compose up -d --build`.

5. Open `http://YOUR-SERVER:8095` in a browser. Type any user name and your password.

6. Fill in the settings page, save it and press **Print now**.

After you change `.env`, run `docker compose up -d` again. Changes on the settings page work right away.

## Change the look

Open **Settings** and go to **The look**. **Preview this look** opens your newest paper in a new tab without saving anything. If an accent color would be hard to read on the paper you picked, the app makes it lighter or darker.

The fonts are part of the app, so your browser does not contact a font service. They are Playfair Display, Source Serif 4, Libre Franklin and UnifrakturCook, all under the SIL Open Font License. Their licenses are in [`morning_paper/fonts`](morning_paper/fonts). Email apps do not load them, so the email copy uses similar fonts that are already on your device.

## Connect your accounts (`.env`)

| Setting | What it is |
|---|---|
| `PAPER_PASSWORD` | Required. The password for the website, at least 8 characters. Each browser stays signed in for 90 days. Changing the password signs every browser out. |
| `INBOX_1_LABEL` | The name shown under each story, such as `Personal inbox`. |
| `INBOX_1_HOST` | The IMAP server. The default is `imap.gmail.com`. |
| `INBOX_1_USER`, `INBOX_1_PASSWORD` | The mail login. Add more inboxes with `INBOX_2_` up to `INBOX_5_`. |
| `CALENDAR_1_URL` | A private iCal link. Add more with `CALENDAR_2_URL` up to `CALENDAR_5_URL`. |
| `ANTHROPIC_API_KEY` | Only for Claude summaries. Make one in the [Claude Console](https://platform.claude.com/). |
| `AI_API_KEY`, `AI_BASE_URL`, `AI_MODEL` | Only for the free or other AI option. The defaults fit [Groq](https://console.groq.com/keys), so Groq needs only the key. |
| `FINNHUB_API_KEY` | Only for stock prices from [Finnhub](https://finnhub.io/). Yahoo Finance and CNBC need no key. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` | Only for the email copy. If your first inbox is Gmail, leave the user and password empty and it is reused. |

**Gmail:** turn on 2-Step Verification, then make an [app password](https://support.google.com/accounts/answer/185833) and use it without the spaces. School and work accounts often block app passwords. If yours does, that inbox cannot be used here.

**Google Calendar:** open the calendar's settings and copy "Secret address in iCal format". Anyone with that link can read the calendar, so treat it like a password.

## Settings page

| Setting | What it does |
|---|---|
| Name | The title at the top of the paper. |
| The look | Paper color, fonts, nameplate, text size, accent color and headline capitals. Past issues change too. |
| Prints at, Time zone | One to six times a day, such as 8:30 AM in `America/New_York`. Clear a time to remove it. If you add a time that has just passed, that issue prints within a minute. |
| Keep past issues | Forever, or delete them after 30 days, 90 days or a year. |
| Mail summaries | No AI, Claude, or free or other AI. See below. |
| Skip Promotions and Social | Leaves out mail that Gmail sorts into those tabs. On by default. Mail in Spam is never read. |
| Messages to show | Up to 5, 10, 15, 20 or 30, counting the top headline. Longer lists get their own section across the page. |
| Stocks | Up to 12 symbols, such as `AAPL`, and where prices come from. An index is `^GSPC` on Yahoo Finance and `.SPX` on CNBC. |
| ZIP or postal code, Country code, Units | Where the forecast is for. |
| News sources | Up to five feed addresses. Look for "RSS" on a news site. For AP News, The Guardian and The Wall Street Journal, the home page address is enough: the app swaps in the right feed. AP has no public feed, so its headlines come through Google News, without excerpts. |
| Email copy | Sends every issue to one address, so three issues a day means three emails. **Print now** never sends email. |

## No AI or Claude?

| | No AI | Claude |
|---|---|---|
| Headlines | The original subject lines | Short headlines written from the message |
| Lead story | Picked by words such as "due" or "security alert" | Picked by reading the messages |
| Where mail text goes | It stays on your server | The sender, subject and up to 1,500 characters of up to 40 messages per inbox go to Anthropic with each issue that has new mail |
| Cost | Free | Roughly 5 to 20 US cents a month with one issue a day, and up to three times that with three. This is an estimate, so check your usage in the Console. |

The Claude option uses `claude-haiku-5-5`. Only mail is sent. News, weather and calendar events never are. If the AI cannot be reached, that day's paper uses the no-AI version and says so.

### More issues and AI tokens

Each issue that has new mail makes one AI request about all unread mail from the last two days. Three issues use at most three times the tokens of one, and issues without new mail use none. The free or other AI option keeps each request under about 8,000 tokens. The log shows what each request really used: `docker compose logs | grep tokens`.

### Free or other AI

This option works with any service that has an OpenAI-style chat API. It sends shorter pieces of each message (up to 500 characters) to fit small free limits.

| Service | `AI_BASE_URL` | Notes |
|---|---|---|
| Groq | leave empty | Has a free plan. [Groq says](https://console.groq.com/docs/your-data) it does not keep requests by default, but may log some for up to 30 days to fix problems or investigate abuse. Turn on Zero Data Retention in its Data Controls. |
| [Ollama](https://ollama.com/) | `http://YOUR-SERVER:11434/v1` | Runs on your own hardware, so mail stays home. Needs several GB of memory. Set `AI_MODEL`. |
| [FreeLLMAPI](https://github.com/tashfeenahmed/freellmapi) | its `/v1` address | Joins many free services and switches between them, so your mail may reach any service you enable there. Set `AI_MODEL`. |

**Be careful with free services.** Some use what you send. Google's [free Gemini terms](https://aistudio.google.com/docs/terms) allow human review and say not to submit personal information, so do not use that plan for mail. Free limits and terms change, so check them yourself.

AI summaries can be wrong. Each story shows its real inbox and sender, and Gmail stories have an **Open email** link, so check the original message before you act on it.

## Privacy and safety

- The app opens your inbox read-only and does not mark mail as read. A Gmail app password itself allows more than reading, so protect `.env`.
- Links, sign-in codes and card-length numbers are removed from mail before it is saved or sent to Claude. The filter is simple and can miss some.
- Saved issues contain parts of your mail and calendar. They are plain files in the `paper-data` Docker volume. **Keep past issues** in the settings can delete old ones for you.
- Ten wrong passwords from one address block it for five minutes. See [SECURITY.md](SECURITY.md) for more, and for how to report a problem.
- Keep the app on your home network or a VPN. Do not open its port to the internet. The password is sent without encryption unless you put the app behind an HTTPS proxy such as Nginx Proxy Manager or Caddy.
- The stock symbols you follow go to the price source you pick. Yahoo Finance and CNBC have no official free service for this, so they may stop working one day; Finnhub does. Prices can be delayed and are not investment advice.
- Your postal code goes to [Open-Meteo](https://open-meteo.com/), which is free for non-commercial use.
- Text from mail and feeds is treated as untrusted. It is shown as plain text, and Claude gets no tools, so a message cannot make it act.

## Troubleshooting

| Problem | What to try |
|---|---|
| The page does not open | Run `docker compose ps`, then `docker compose logs`. If the port is taken, change `8095` in `compose.yaml`. |
| The container keeps restarting | `PAPER_PASSWORD` is probably empty or shorter than 8 characters. The log will say so. |
| "Too many wrong passwords" | Wait five minutes, or restart the app. |
| "Personal inbox could not be read" | Check the user and app password. Look in the log for the kind of error. |
| A news source shows nothing | Use the site's RSS address, not its home page. Some old feeds still open but stopped updating. For The Wall Street Journal, `https://feeds.content.dowjones.io/public/rss/RSSWorldNews` works. |
| "Weather could not be read" | Check the postal code and the two-letter country code. |
| "This page is out of date" | The app restarted while the page was open. Reload it and try again. |
| No mail appears | Only unread mail from the last two days is used, and receipts are left out. After you connect an inbox, press **Print now** to remake today's issue. |

## Update, back up, remove

```sh
git pull && docker compose pull && docker compose up -d   # update
docker compose cp morning-paper:/data ./paper-backup    # back up settings and issues
docker compose down                                     # stop, but keep your papers
```

`docker compose down -v` also deletes every saved issue and your settings.

## The code

| File in `morning_paper/` | Job |
|---|---|
| `config.py` | Reads settings and secrets, and checks the settings form |
| `sources.py` | Gets the weather, stocks, feeds, calendars and mail |
| `text.py` | Turns HTML into short plain text and hides codes |
| `writer.py` | Writes the mail page, with or without Claude |
| `edition.py` | Puts one issue together |
| `render.py`, `picture.py` | Lay out the page and draw the weather picture |
| `press.py` | Saves issues and prints on schedule |
| `web.py`, `templates/` | The website |
| `mailer.py` | Sends the optional email copy |

To work on it without Docker (Python 3.11 or newer):

```sh
python -m venv .venv
. .venv/bin/activate             # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest
python -m morning_paper sample   # writes sample pages to samples/
```

## License

[MIT](LICENSE). Classic newspapers inspired the layout. This project is not connected to any newspaper.
