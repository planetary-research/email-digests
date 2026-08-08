"""
Send a weekly digest by email of new publications to the Planetary Exploration
Newsletter.

This script should be run weekly using cron before Saturday noon. All new
publications will be sent, with the starting time period corresponding to
00:00 UTC on start_weekday (0 = monday, 6 = sunday) and the ending time
corresponding to seven days later at 00:00 UTC. By default, the time period
is from the preceding saturday to the end of day friday.

Note that PEN wants strict ASCII with no accented characters, initialized
first names, and the use of et al. for more than 2 authors.
"""
import sys
import os
import datetime
from dateutil.relativedelta import relativedelta
import requests
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv
from unidecode import unidecode


load_dotenv()
smtp_email = os.getenv('smtp_email')
smtp_email_name = os.getenv('smtp_email_name')
smtp_reply_email = os.getenv('smtp_reply_email')
smtp_reply_email_name = os.getenv('smtp_reply_email_name')
smtp_password = os.getenv('smtp_password')
smtp_server = os.getenv('smtp_server')
smtp_port = os.getenv('smtp_port')
email_digest = os.getenv('PEN_email_recipient')
if os.getenv("send_mail").lower() == "true":
    send_mail = True
else:
    send_mail = False
start_weekday = int(os.getenv('start_weekday'))
issn = os.getenv('ISSN')
journal_name = os.getenv('journal_name')
editor = os.getenv('editor')
journal_url = os.getenv('journal_url')


def get_publications(start_date, end_date):
    api_url = f'https://api.crossref.org/journals/{issn}/works?filter=from-pub-date:{start_date},until-pub-date:{end_date}'

    try:
        response = requests.get(api_url)
    except Exception as e:
        print(f'{datetime.datetime.now()}: Error: get_publications')
        raise

    if response.status_code == 200:
        posts = response.json()
        return posts
    else:
        print(f'{datetime.datetime.now()}: Error: get_publications response {response.status_code}')
        raise


def initials(str, spaces=True):
    """
    Convert names into intials. If spaces is True, add a space between
    each grouping that doesn't have a hyphen. Note that names that are only
    one character long will have a period added to their abbreviation, and any
    grouping that ends in a period will not be shortened.

    Example: Jean-Pierre J.-P. J. P. J.P. O X Ph. J.-Ph.
    Returns (spaces=False): J.-P.J.-P.J.P.J.P.O.X.Ph.J.-Ph.
    Returns (spaces=True): J.-P. J.-P. J. P. J. P. O. X. Ph. J.-Ph.
    """
    h_strings = str.split('-')
    temp2 = []
    for h_string in h_strings:
        sh_strings = h_string.split(' ')
        temp = []
        for sh_string in sh_strings:
            n = sh_string.count('.')
            if n == 0:
                if len(sh_string) > 1:
                    t = sh_string[0] + '.'  # abbreviate name
                else:
                    t = sh_string + '.'  # add a period after the name when the name is only one letter.
            elif n == 1:
                t = sh_string  # don't alter stings that are already abbreviated.
            else:
                if spaces:
                    t = sh_string.replace('.', '. ', count=sh_string.count('.') - 1)  # if there are more than 1 period, add spaces after the period
                else:
                    t = sh_string

            temp.append(t)
        if spaces:
            temp = ' '.join(temp)
        else:
            temp = ''.join(temp)

        temp2.append(temp)

    final = '-'.join(temp2)
    return final


# Determine date interval to use to digest.
datetime_now = datetime.datetime.now()
date_now = datetime_now.date()  # Today's date (no time)

# One week, ending midnight the day before date_now
stop = date_now - relativedelta(days=1)
start = date_now - relativedelta(days=7)

# Determine how many days are between date_now and the weekday of stop.
offset = stop.weekday() - (start_weekday - 1)
if offset < 0:
    offset += 7

stop = stop - relativedelta(days=offset)
start = start - relativedelta(days=offset)

# Get publications
publications = get_publications(start.isoformat(), stop.isoformat())

print(f'{datetime.datetime.now()}: {start.strftime("%B %d, %Y")} to {stop.strftime("%B %d, %Y")}. {len(publications['message']['items'])} publications')
if len(publications) == 0:
    sys.exit()

message = f'{journal_name.upper()} - NEW PAPERS\n\n'
message += 'Direct Links to Open Access Papers\n\n'
message += f'{editor}\n'
message += f'{journal_url}\n'

for pub in publications['message']['items']:
    if len(pub['author']) == 1:
        author_string = initials(pub['author'][0]['given'], spaces=False) + ' ' + pub['author'][0]['family']
    elif len(pub['author']) == 2:
        author_string = initials(pub['author'][0]['given'], spaces=False) + ' ' + pub['author'][0]['family']
        author_string += ' & ' + initials(pub['author'][1]['given'], spaces=False) + ' ' + pub['author'][1]['family']
    else:
        author_string = initials(pub['author'][0]['given'], spaces=False) + ' ' + pub['author'][0]['family'] + ' et al.'

    message += '\n' + pub['title'][0] + '\n'
    message += author_string + '\n'
    message += f'https://doi.org/{pub['DOI']}' + '\n'

message = unidecode(message)  # PEN wants strict ASCII
# print(message)

# Send email
if send_mail and len(publications['message']['items']) > 0:
    msg = EmailMessage()
    msg['From'] = f'{smtp_email_name} <{smtp_email}>'
    msg['To'] = email_digest
    msg['Subject'] = f'[{journal_name}] New open access articles: {start.strftime("%B %d, %Y")} to {stop.strftime("%B %d, %Y")}'
    msg['Reply-To'] = f'{smtp_reply_email_name} <{smtp_reply_email}>'
    msg.set_content(message)
    # msg.add_alternative(message, subtype='html')

    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_server, 465) as server:
                server.login(smtp_email, smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_server, smtp_port) as server:
                server.starttls()  # Secure the connection
                server.login(smtp_email, smtp_password)
                server.send_message(msg)
        print(f'{datetime.datetime.now(datetime.UTC)}: Email sent')
    except Exception as e:
        print(f'{datetime.datetime.now(datetime.UTC)}: Email failed')

else:
    print(f'{datetime.datetime.now(datetime.UTC)}: {start.strftime("%B %d, %Y")} to {stop.strftime("%B %d, %Y")}. No email sent')
