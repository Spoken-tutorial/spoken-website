"""
List TestAttendance rows whose student is not in the batch of the test's training.

A row is a mismatch when the test is linked to a training (Test.training) that has
a batch (TrainingRequest.batch), and there is no StudentMaster row for
(TestAttendance.student, Test.training.batch).

Rows are selected by the test date (Test.tdate) falling in the given month/year.
Read-only: nothing is written to the database.

Usage:
    python manage.py find_test_attendance_batch_mismatch --month 11 --year 2026
    python manage.py find_test_attendance_batch_mismatch --month 11 --year 2026 --csv mismatch.csv
"""
import csv

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Exists, OuterRef

from events.models import StudentMaster, TestAttendance

FIELDS = [
    ('id', 'test_attendance_id'),
    ('test_id', 'test_id'),
    ('test__tdate', 'test_date'),
    ('test__training_id', 'training_id'),
    ('test__training__batch_id', 'training_batch_id'),
    ('student_id', 'student_id'),
    ('mdluser_id', 'mdluser_id'),
    ('mdluser_firstname', 'firstname'),
    ('mdluser_lastname', 'lastname'),
    ('status', 'status'),
    ('is_cancel', 'is_cancel'),
]


class Command(BaseCommand):
    help = ("List TestAttendance rows (by test date month/year) where the student "
            "does not belong to the batch of the test's training.")

    def add_arguments(self, parser):
        parser.add_argument('--month', type=int, required=True, help='Month 1-12 of Test.tdate.')
        parser.add_argument('--year', type=int, required=True, help='Year of Test.tdate, e.g. 2026.')
        parser.add_argument('--csv', dest='csv_path',
                            help='Also write the mismatched rows to this CSV file.')

    def handle(self, *args, **options):
        month, year = options['month'], options['year']
        if not 1 <= month <= 12:
            raise CommandError('--month must be between 1 and 12.')

        base = TestAttendance.objects.filter(test__tdate__year=year, test__tdate__month=month)
        total = base.count()

        # Rows we cannot compare: no student, no training on the test, or training without a batch.
        comparable = base.filter(student__isnull=False,
                                 test__training__isnull=False,
                                 test__training__batch__isnull=False)
        skipped = total - comparable.count()

        in_batch = StudentMaster.objects.filter(student_id=OuterRef('student_id'),
                                                batch_id=OuterRef('test__training__batch_id'))
        mismatched = (comparable.annotate(in_batch=Exists(in_batch))
                      .filter(in_batch=False)
                      .order_by('test__tdate', 'test_id', 'id')
                      .values_list(*[f for f, _ in FIELDS]))

        headers = [h for _, h in FIELDS]
        writer = None
        csv_file = None
        if options['csv_path']:
            csv_file = open(options['csv_path'], 'w', newline='')
            writer = csv.writer(csv_file)
            writer.writerow(headers)

        count = 0
        try:
            self.stdout.write('\t'.join(headers))
            for row in mismatched.iterator():
                count += 1
                self.stdout.write('\t'.join(str(v) for v in row))
                if writer:
                    writer.writerow(row)
        finally:
            if csv_file:
                csv_file.close()

        self.stdout.write(self.style.SUCCESS(
            'Month %02d/%s: %s test attendance rows, %s skipped (no student / training / batch), '
            '%s batch mismatches.' % (month, year, total, skipped, count)))
        if options['csv_path']:
            self.stdout.write('Written to %s' % options['csv_path'])
