# Wordspace

A small, local vocabulary quiz using a Notion simple table and SQLite. Requires Python 3.9 or newer; no dependencies to install.

Run `python3 app.py`. The app only listens on your computer. Keep `quiz.sqlite3` private: it contains your Notion integration token and quiz progress. Back up this file while the app is stopped.

## Connect Notion

1. Create an internal integration in Notion and copy its token. Give the integration read access to content.
2. On the Notion page containing the table, open the page menu and add your integration under Connections.
3. In Wordspace, open settings, enter the page URL and token, and select **Save & sync**. If several tables have the same headers, choose the right one.
4. Use **Sync from Notion** whenever you want new or updated words. There is no automatic sync.

The table needs a header row with `Word`, `Synonym`, and `Usage`. Each Word cell needs the word on its first line and its meaning on the next line, optionally starting with a bullet. Empty synonyms and usage are fine. Rows without a word and meaning are skipped. Notion table cell formatting may vary; check the imported words after the first sync.

Each quiz has 20 seconds per selected word. New means never answered; needs practice means the most recent result was incorrect; favorites are manually selected; mix includes all words. A submitted answer is compared with the meaning and your saved accepted answers, ignoring capitalization and extra whitespace. For other answers, mark yourself correct or incorrect. You can change each result in the review. When you finish the review, answers marked correct are saved as accepted answers for future quizzes; other submitted answers are discarded from memory. A timer expiration or leaving a quiz leaves unsubmitted words unanswered.

Choose **Word → meaning** to recall a definition, or **Meaning → word** to recall the word from its definition. Both directions use the same word selection and share practice history and favorites. Accepted answers are stored separately for each direction, so a word you accept in reverse mode cannot be mistaken for a meaning.


<img width="1144" height="379" alt="image" src="https://github.com/user-attachments/assets/27b6e544-f5ec-4a5f-9b23-1578116fac7c" />
<img width="1154" height="770" alt="image" src="https://github.com/user-attachments/assets/1482569f-2252-4368-9bcf-48aa651e3ac4" />
<img width="1152" height="898" alt="image" src="https://github.com/user-attachments/assets/8c737e7d-3d30-4b55-bf0a-afc178af958a" />
<img width="1152" height="898" alt="image" src="https://github.com/user-attachments/assets/8ecb3e49-7ec0-4536-840f-06ef1e00af3b" />

