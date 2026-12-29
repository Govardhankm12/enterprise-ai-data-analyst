import re


PII_COLUMNS = {
    "email"
}


def mask_email(email):

    if not email or "@" not in email:
        return email

    username, domain = email.split("@", 1)

    if len(username) <= 1:
        masked_username = "*"
    else:
        masked_username = username[0] + "***"

    return masked_username + "@" + domain


def mask_pii(row):

    row = row.copy()

    for column in PII_COLUMNS:

        if column in row and row[column] is not None:
            row[column] = mask_email(row[column])

    return row