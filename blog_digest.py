"""
Send a weekly digest by email of new blog posts from a wordpress site.

This script should be run weekly using cron, and all posts in a one week
time period will be sent. The starting time period corresponds to 00:00 UTC
on start_weekday (0 = monday, 6 = sunday), and the ending time corresponds to
seven days later at 00:00 UTC.

By running the cron job on a day that is different than start_day, the newest
published posts will not sent between start_day + 7 and the day the cron is
run. This allows editors time to moderate any spam posts before the email is
sent.

The default behavior is to run the cron on Sunday at 16:00 (Paris time) and to
include posts from Saturday morning (00:00 UTC) until the end of the day
Friday.
"""
import os
import sys
import datetime
from dateutil.relativedelta import relativedelta
import requests
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()
smtp_email = os.getenv('smtp_email')
smtp_email_name = os.getenv('smtp_email_name_blog')
smtp_reply_email = os.getenv('smtp_reply_email')
smtp_reply_email_name = os.getenv('smtp_reply_email_name')
smtp_password = os.getenv('smtp_password')
smtp_server = os.getenv('smtp_server')
smtp_port = os.getenv('smtp_port')
email_digest = os.getenv('blog_email_recipient')
if os.getenv("send_mail").lower() == "true":
    send_mail = True
else:
    send_mail = False
start_weekday = int(os.getenv('start_weekday'))
per_page = os.getenv('per_page')
blog_name = os.getenv('blog_name')
blog_url = os.getenv('blog_url')
raw_category_order = os.getenv('category_order')
category_order = [int(item) for item in raw_category_order.split(';')]


def get_posts(start_date, end_date, per_page=per_page, auth=None):
    api_url = f'{blog_url}/wp-json/wp/v2/posts?after={start_date}&before={end_date}&per_page={per_page}'

    try:
        response = requests.get(api_url, auth=auth)
    except Exception as e:
        print(f'{datetime.datetime.now(datetime.UTC)}: Error: get_posts')
        raise

    if response.status_code == 200:
        posts = response.json()
        return posts
    else:
        print(f'{datetime.datetime.now(datetime.UTC)}: Error: get_posts response {response.status_code}')
        raise


def get_categories():
    api_url = f'{blog_url}/wp-json/wp/v2/categories'

    try:
        response = requests.get(api_url)
    except Exception as e:
        print(f'{datetime.datetime.now(datetime.UTC)}: Error: get_categories')
        raise

    if response.status_code == 200:
        temp = response.json()
        categories = {}
        for i, category in enumerate(temp):
            categories[temp[i]['id']] = temp[i]['name']
        return categories
    else:
        print(f'{datetime.datetime.now(datetime.UTC)}: Error: get_categories response {response.status_code}')
        raise


def get_coauthors(post_id, auth=None):
    api_url = f'{blog_url}/wp-json/coauthors/v1/coauthors?post_id={post_id}'

    try:
        response = requests.get(api_url, auth=auth)
    except Exception as e:
        print(f'{datetime.datetime.now(datetime.UTC)}: Error: get_coauthors')
        raise

    if response.status_code == 200:
        coauthors = response.json()
        return coauthors
    else:
        print(f'{datetime.datetime.now(datetime.UTC)}: Error: get_coauthors response {response.status_code}')
        raise


# Determine date interval to use to digest.
date_now = datetime.datetime.now(datetime.UTC)

# Today's date with time set to 0
date_now_zero = datetime.datetime(date_now.year, date_now.month, date_now.day, tzinfo=datetime.UTC)

stop = date_now_zero  # today at 00:00
start = date_now_zero - relativedelta(days=7)  # today at 00:00 - 7 days

# Determine how many days are between date_now and the weekday of stop.
# By having an offset, this allows a grace period for editors to moderate
# posts, if necessary.
offset = date_now.weekday() - start_weekday
if offset < 0:
    offset += 7

stop = stop - relativedelta(days=offset)
start = start - relativedelta(days=offset)

# For some reason, the API doesn't seem to work with +00:00 added to times
start_time = start.isoformat().replace('+00:00', 'Z')
stop_time = stop.isoformat().replace('+00:00', 'Z')

# Get posts and categorires
categories = get_categories()
posts = get_posts(start_time, stop_time)

print(f'{datetime.datetime.now(datetime.UTC)}: {start.strftime("%B %d, %Y")} to {(stop - relativedelta(days=1)).strftime("%B %d, %Y")}. {len(posts)} posts')
if len(posts) == per_page:
    print(f'WARNING: A maximum of {per_page} posts are returned. Increase per_page.')
if len(posts) == 0:
    sys.exit()

message = (
        '<style>\n' +
        '.excerpt p {\n' +
        '    margin-top: 0.5em;\n' +
        '}\n' +
        '</style>\n'
    )
message += (
    '<div>\n' +
    f'<h2>{blog_name}</h2>\n' +
    '<p>WEEKLY DIGEST\n' +
    '<br />' + start.strftime("%B %d, %Y") + ' to ' + (stop - relativedelta(days=1)).strftime("%B %d, %Y") + '</p>\n<br />\n'
    )

for index in category_order:
    num = 0

    for post in posts:
        if index == post['categories'][0]:
            if num == 0:
                message += f'<h3>{categories[index]}</h3>\n'
                message += '<ul>\n'

            num += 1
            coauthors = get_coauthors(post['id'])

            if len(coauthors) == 1:
                author_string = coauthors[0]['display_name']
            elif len(coauthors) == 2:
                author_string = f'{coauthors[0]['display_name']} and {coauthors[1]['display_name']}'
            else:
                author_string = f'{coauthors[0]['display_name']} and {len(coauthors) - 1} coauthors'

            message += f"<li><a href='{post['link']}'>{post['title']['rendered']}</a><br />\n"
            message += f'{author_string} <span style="color: #666;">({post['date_gmt'].split('T')[0]})</span><br />\n'
            message += f'<span class="excerpt">{post['excerpt']['rendered']}</span>\n'
            message += '</li>\n'

    if num != 0:
        message += '</ul>\n'

message += '</div>'

# Send email
if send_mail and len(posts) > 0:
    msg = EmailMessage()
    msg['From'] = f'{smtp_email_name} <{smtp_email}>'
    msg['To'] = email_digest
    msg['Subject'] = f"[{blog_name}] Weekly digest"
    msg['Reply-To'] = f"{smtp_reply_email_name} <{smtp_reply_email}>"
    msg.add_alternative(message, subtype='html')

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
    print(f'{datetime.datetime.now(datetime.UTC)}: {start.strftime("%B %d, %Y")} to {(stop - relativedelta(days=1)).strftime("%B %d, %Y")}. No email sent')
