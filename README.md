# LinguaFlow 2.3 · AI English Tutor

**[Open LinguaFlow](https://airzhixian-cloud.github.io/linguaflow-with-chat/)** · [Everyday English](https://airzhixian-cloud.github.io/linguaflow-with-chat/#chat) · [English × EQ](https://airzhixian-cloud.github.io/linguaflow-with-chat/#chat/eq) · [Download the single-file app](https://github.com/airzhixian-cloud/linguaflow-with-chat/raw/refs/heads/main/linguaflow.html)

Start with a draft that mixes Chinese and English. Learn why each edit helps, save expressions you often get wrong, and practice them in conversations and spelling drills. Open the app to try the offline demo without signing up. GitHub Pages hosts the static frontend. You can set up an online model and account sync independently.

## Explore the latest version

| Page | What to try |
| --- | --- |
| [AI Writing](https://airzhixian-cloud.github.io/linguaflow-with-chat/#write) | Select **Work Email** and open **Writing Coach**. Choose a level from A2 to C1, a purpose, and a focus. Analyze your draft to see a translation, grammar rules, examples, and fill-in-the-blank exercises. Apply or undo individual edits, save explanations of mistakes, or hide the answers and rewrite the draft. |
| [Conversation Practice](https://airzhixian-cloud.github.io/linguaflow-with-chat/#chat) | Choose one of five scenarios or start a conversation using words from your vocabulary list. Set the correction mode. Use **Listen and Repeat** to adjust playback speed and speak along with an example, or turn on **Continuous Voice**. |
| [English × EQ](https://airzhixian-cloud.github.io/linguaflow-with-chat/#chat/eq) | Review English corrections one by one alongside your original wording. Listen to Chinese and English examples, practice your tone, and try again. You can also create scenarios, keep a journal, explore the skills toolkit, and schedule five review sessions. |
| [Vocabulary](https://airzhixian-cloud.github.io/linguaflow-with-chat/#vocab) | Add a flashcard with a definition and practice spelling the word. Revisit mistakes in **Weak Words**. You can also flip cards to rate your recall, choose words for a conversation, or import and export cards. |
| [AI Rewrite](https://airzhixian-cloud.github.io/linguaflow-with-chat/#rewrite) | Import a draft from the writing editor and compare formal, conversational, and academic versions. Listen to a version or send it back to the editor. |
| [Learning Report](https://airzhixian-cloud.github.io/linguaflow-with-chat/#report) | Review this week's practice, trends over the past seven days, writing suggestions by category, spelling scores, and self-ratings. Follow the recommendations to decide what to practice next. |
| Account and Data | Select the cloud icon in the upper right to export an encrypted backup or sign in to your own sync service. |

### Your first English × EQ session

1. Open **Conversation Practice → English × EQ**. Search for `client demo` to find **Turning Down Your Boss's Request for Overtime**. Select **Start Local Practice** to try it without an API or an account.
2. Try saying “I can't come in on Saturday. I can hand over the slides by Friday.” Set a boundary first, then offer a handoff you can manage. You can dictate in English or type in a mix of Chinese and English.
3. On desktop, the panel on the right shows English corrections, communication tips, and examples. On mobile, open **Dual Feedback**. Add *hand over* to your vocabulary list. If your boss asks whether you can come in for just two hours, expand **What Should I Say Next?** and practice another reply.
4. To pause, wait for **Saved** to appear in the upper right before closing the page. You can also select **Save Progress**. Next time, open [English × EQ](https://airzhixian-cloud.github.io/linguaflow-with-chat/#chat/eq) in the same browser and select **Resume Practice**, or pick a different session from **Conversation History**.
5. When you're done, select **End and Review**. You can rate yourself first or go straight to a recap of the feedback you've received. Online, you can also request an **AI Session Review**. Choose **Retry a Key Line** to try a different strategy and compare both replies.

The app includes 18 scenarios across 6 categories and covers 9 skills. Practice a conversation, swap roles, simulate a group discussion, or revisit your own words. The scenarios, behavioral criteria, practice flow, and illustrations come from [EQ Coach](https://github.com/airzhixian-cloud/eq-coach/tree/79b19816127fcda8f0d1202b4965f1f831cfdf71). The [practice guide](EQ_COACH.md) covers custom scenarios, progress tracking, privacy, and online requests.

### Compare your words with bilingual examples

In **Breaking the Silence After an Argument with Your Partner**, try replying `I am not want to figth,too.` The conversation keeps your original message and shows `I don't want to fight either.` underneath. Expand the correction to see explanations of the grammar, spelling, and wording. The right panel on desktop or **Dual Feedback** on mobile offers Chinese and English examples tailored to the relationship. Select **Recall from Chinese** to try saying the line yourself, or **Retry This Line** to put the corrected version in your draft and keep editing.

By default, English × EQ creates flashcards for spelling mistakes it can trace to your own words, such as `figth → fight`. Select **Practice Misspelled Words** or open **Conversation Spelling** in Vocabulary to practice just those words. You can turn off automatic collection before starting a session. The setting stays in your current browser. **Free Chat** skips corrections and word collection. [See the full example and limitations](EQ_COACH.md#原句校对与中文示范).

### Understand your results

- Review intervals adapt to each word's difficulty and your answers. Spelling accuracy counts all attempts. Regular cards ignore capitalization. Correction cards are case-sensitive. Answers are checked against the target expression on the card, so a synonym may count as incorrect.
- The self-rated recall rate is the share of cards you rate **Remembered** or **Very Easy** after flipping them. Reports compare the same days of the week with the previous week. XP tracks participation. Analyzing a draft, having a conversation, or reviewing words counts as a daily check-in.
- Listen and Repeat compares the browser's transcript with the target sentence word by word. It cannot assess individual sounds, accent, or fluency. Speech recognition depends on browser support, network access, and microphone permission. You can keep typing if voice input is unavailable.
- Local communication tips use Chinese and English keywords and assign no scores. AI behavior ratings apply only to specific phrases the model can quote from the current session. Interpret them in context. They do not measure your emotional intelligence.

## Connect a model

### Offline demo (default)

Open `linguaflow.html` directly or visit the web app. Offline mode uses a small dictionary, sample rules, and scripted conversations to help you learn the controls. An online model can analyze a wider range of free-form input.

### Connect directly from your browser

In **API Settings**, choose OpenAI, DeepSeek, or a compatible custom provider. Check the base URL, model name, and API key. The provider must allow cross-origin requests from your browser. Send personal keys only to providers you trust. Custom providers let you leave the key blank.

1. For Astra, choose OpenAI, set the base URL to `https://api.openai.com/v1`, and enter `gpt-6.3-astra` as the model. Start with **Auto** for the API endpoint.
2. Enter your key and select **Test Connection**. The test asks the model to return `{"ok":true}` and may incur charges. Check the request path, the model ID returned by the provider, and the response time. The app indicates when the provider omits the model ID. Save the settings after a successful test.
3. If the app reports an incompatible endpoint, select **Responses** and test again. When you choose an endpoint explicitly, the app sticks to that path. Resolve model access, organization verification, and quota issues in the relevant API project. You do not need to share your key or full network logs.

For Astra, the app omits `temperature` and `response_format`. In Auto mode, if the official OpenAI service explicitly rejects Chat Completions, the app tries the Responses API with the same model. Once a direct connection succeeds, the page reuses that endpoint. For other models, if the provider explicitly rejects an optional parameter, the app can remove it and retry once. The app never switches models automatically.

### Optional local model proxy

Use Python 3.10+ and set `OPENAI_API_KEY` on the server. Optionally set `OPENAI_BASE` for the service URL and `LF_MODEL` for the default model.

```bash
python3 -m pip install fastapi uvicorn httpx 'pydantic>=2'
python3 -m uvicorn server:app --host 127.0.0.1 --port 8100
```

Open `http://127.0.0.1:8100/linguaflow.html` and select **LinguaFlow Backend Proxy** in **API Settings**. Set the base URL to `http://127.0.0.1:8100/v1`. Leave the model field blank to use the server default. The proxy also provides structured endpoints at `/api/analyze`, `/api/chat`, `/api/rewrite`, and `/api/report`. Set `LF_ALLOWED_ORIGINS` to a comma-separated list of allowed origins.

Set up HTTPS, authentication, and usage limits before exposing the proxy publicly. The web app's origin is `https://airzhixian-cloud.github.io`. Signing in to a sync account only manages learning records. It does not secure the model proxy.

## Switch devices or back up your data

**Encrypted files**

Open **Account and Data → Encrypted Backup**, enter a separate password of 10 to 128 characters, and export a `.lfbackup` file. On the other device, enter the same password, select **Restore File**, and check the record counts before confirming. If you lose the password, you cannot recover the backup. The regular JSON export from Vocabulary contains only flashcards and is unencrypted.

**Cloud sync**

[Set up the standalone sync service](SYNC.md) or [deploy it with Docker](deploy/README.md) on a trusted server and set an invite code. In **Cloud Sync**, enter the HTTPS service URL, register, and sign in. Upload manually from the first device. On the other device, sign in, refresh, check the version, and download. The service uses SQLite to store the latest encrypted snapshot for each account. You can clear your cloud data or permanently delete your account.

**Resume conversations on another device**

In **Account and Data**, select the option to include English × EQ conversation history in this export or upload. On the other device, restore the file or download the snapshot, then open **Conversation History** and choose a session. Transfers exclude conversation history by default. See [Saving and restoring conversations](EQ_COACH.md#保存和恢复对话).

**What gets overwritten**

Each upload replaces the entire cloud snapshot. If you leave conversation history unchecked, the upload also removes any conversations previously stored in the cloud. When restoring a snapshot locally, included conversation history replaces your local history. If the snapshot omits it, your local conversations stay intact. All other records are overwritten without merging. If both devices have new data, export a separate backup from each one first.

The service rejects outdated uploads if another device has already updated the cloud version. Restoring reloads the page, so you lose temporary conversations and your current sign-in session on that page. Signing out leaves local records intact.

## Privacy

- The current browser stores drafts, the original texts from your last 20 writing analyses, vocabulary, and progress for this site. On shared devices, use separate browser profiles or back up your data and clear local learning records under **What Data Is Included?**
- The browser encrypts file backups and account sync data. Both include flashcards (including collected misspellings and their corrections), review progress, practice statistics, writing drafts and history, preferences, EQ review statistics, favorites, plans, and any custom scenarios, journal entries, actions, and before-and-after replies you explicitly save. English × EQ saves conversation history locally by default. You can turn this off before a session. The app only includes conversation history if you explicitly select it for that export or upload. Backups exclude model settings, API keys, Everyday English chats, temporary self-ratings, and recordings.
- Saving model settings stores only the provider, URL, model name, and endpoint preference. Reenter your direct connection key after refreshing the page. If you used an older version, save your settings again to remove any key stored locally by that version.
- When **Analyze on Pause** is on, the app analyzes your draft about 1.8 seconds after you stop typing. Online writing analysis sends your current draft, learning goals, and relevant mistake counts by category.
- Your browser provider may process speech online. The app does not save recordings. In online Continuous Voice mode, the app sends the transcript to your chosen model for up to 5 turns each time you start it. You can stop at any time.

## Development and testing

The frontend file `linguaflow.html` contains all HTML, CSS, JavaScript, and offline exercises. No build step is required. Opening the file directly displays icons in place of scenario illustrations. To see the original illustrations, run `python3 -m http.server 3000 --bind 127.0.0.1` from the repository root and open `http://127.0.0.1:3000/#chat/eq`.

The repository's `index.html` redirects to the app and preserves the URL fragment. GitHub Pages publishes from the root of the `gh-pages` branch. Both HTML entry points on that branch use the full app that passed the tests. Keep `.nojekyll` and the matching version of `assets/eq/` on that branch too.

After installing the backend dependencies above, run the tests.

```bash
python3 -m pip install 'playwright>=1.45'
python3 -m playwright install chromium
python3 -B -m unittest -v
```

The browser tests are skipped if Playwright or Chromium is missing. The tests use mock model and speech responses. Cross-device integration tests use two separate browser sessions, a local static site, a standalone sync service, and a temporary database.
