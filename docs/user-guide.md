# IntelSync user guide

For SEPC staff who look up, check and export company contacts.

## Signing in

You need an invitation link from an administrator. It works once and expires after three days.
Open it, enter your name and choose a password. If you forget your password, ask an administrator
for a reset link.

What you can do depends on your role:

| Role | Can do |
|---|---|
| Viewer | Search, read and export |
| Analyst | Also add and edit companies, start research, decide reviews, handle alerts, erase people |
| Admin | Also invite people, change roles, manage sectors and delete companies |

## Adding companies

Open **Add** and choose one of three ways:

- **Search the web.** Choose a sector, a place, or describe what the companies do. Untick anything
  that is not a real company, then add the rest.
- **Paste a list.** One company per line: name, website, country, sector. Only the name or the
  website is needed. You can also open a CSV file. Up to 500 at a time.
- **One company.** Enter a name, and a website if you know it.

Research starts by itself. Companies already in the register are skipped.

## Reading a company page

The person to call first is at the top, under **Best contact for SEPC**. Heads of international
business and exports come first, then business development, then the chief executive.

Press the **”** mark beside any value to see the words it came from, the page, and the date it was
read. Facts without a matching passage on the page are never saved.

### How far to trust an email

| Label | Meaning |
|---|---|
| Verified | An email checking service confirmed that the mailbox accepts mail |
| Published | It is printed on a web page, or a colleague entered it. Nobody has tested it |
| Uncertain | It was tested and the result is uncertain |
| Guess | Worked out from how the company writes its other addresses. It may not exist |
| Does not work | It was tested and does not work. It is shown crossed out and never exported |

Do not send a mass mailing to guessed or uncertain addresses. Mail that bounces can get SEPC's own
email marked as spam.

## Correcting something

Press **Edit**. What you enter is marked as entered by hand, and research never overwrites it. If
research later finds something different, it asks you under **Review**.

To record that someone has gone, open the **…** menu beside their name and choose
**Has left the company**.

## Review

Research puts a finding here when it is unsure, or when it disagrees with something a person
entered. Read the quote, then accept it or keep things as they are. Nothing here is used until
someone decides.

## Alerts

Alerts tell you what changed since the last check: a new leader, someone who may have left, a moved
website, a closure. Press **Handled** once you have dealt with one.

Every company is checked again automatically, by default every 60 days. The labels **Up to date**,
**Due a check** and **Out of date** show how old its research is.

## Exporting

On **Companies**, set the filters you want and press **Export**. You get Excel or CSV, with one, three
or ten contacts per company. Every email has its reliability beside it. For a PDF of one company,
open its page and press **Print or PDF**.

Exports contain personal details. IntelSync records who exported what, so keep the files private
and delete them when you no longer need them.

## When someone asks not to be listed

Open the company page, press **…** beside their name and choose **Erase and never add again**. This
deletes their name, contact details and every quote that mentions them, and cannot be undone. Only
a scrambled fingerprint is kept, which stops research from adding them to that company again.

Files exported earlier are not changed. Delete the person from those yourself.

If a whole company asks, an admin can delete it and tick **They asked not to be listed**.

## When research does not work

| Message | What it means |
|---|---|
| The website refuses automated visits | The site blocks tools like this one. Enter the details by hand |
| The website asks automated tools not to read this page | We respect that. Enter the details by hand |
| Waiting for research, but nothing is being processed | The research worker is not running. Tell whoever runs the server |
| Not set up | An administrator has to add a service key on the server |

A failed run never removes what was already known.
