import re
from django.core import validators
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError
from django.contrib.auth.validators import ASCIIUsernameValidator
from django.core.validators import EmailValidator
from django.core.exceptions import ValidationError
import csv

class ASCIIValidator(validators.RegexValidator):
    regex = r'^[\w .@+-]+\Z'
    flags = re.ASCII


class LastNameValidator(validators.RegexValidator):
    regex = r'^[\w ./()\-]+\Z'
    flags = re.ASCII
    message = _("Last name must contain only letters, numbers, spaces, dots, hyphens, slashes, or parentheses.")



def validate_student_csv_row(raw_line, row_num):

    try:
        ASCIIValidator(regex=r'^[\w .,@+/()\-]+\Z')(raw_line)
    except ValidationError:
        return (
            None,
            f"Row {row_num}: You have an invalid character in this row. Only English characters, digits and special characters like '@.-_' are allowed. Please check all the fields in this row.",
            False,
        )

    rows = list(csv.reader([raw_line], delimiter=',', quotechar='|'))
    if not rows or len(rows[0]) != 4:
        col = rows[0] if rows else []
        return (
            col,
            f"Row {row_num}: Only four fields (First Name, Last Name, Email, Gender) must be available in this row.",
            False,
        )

    col = rows[0]
    field_errors = []
    email_error = None

    try:
        ASCIIValidator()(col[0].strip())
    except ValidationError:
        field_errors.append(f"First name '{col[0]}' has errors.")

    try:
        LastNameValidator()(col[1].strip())
    except ValidationError:
        field_errors.append(f"Last name '{col[1]}' has errors.")

    try:
        email = col[2].strip()
        EmailValidator()(email)
        ASCIIUsernameValidator()(email)
    except ValidationError:
        email_error = f"Email '{col[2]}' has errors."

    try:
        ASCIIValidator()(col[3].strip())
    except ValidationError:
        field_errors.append(f"Gender '{col[3]}' has errors.")

    if field_errors or email_error:
        all_errors = field_errors + ([email_error] if email_error else [])
        email_only_error = bool(email_error and not field_errors)
        return col, f"Row {row_num}: " + " ".join(all_errors), email_only_error

    return col, None, False


def validate_csv_file(csv_file):
    try:
        file_data = csv_file.read().splitlines()
        if len(file_data) == 0:
            raise ValidationError('Csv file is empty.')
        return [f.decode('utf-8') for f in file_data]
    except ValidationError:
        raise
    except Exception:
        raise ValidationError('File format is wrong.')