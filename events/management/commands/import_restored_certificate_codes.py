import csv

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from events.models import TestAttendance


class Command(BaseCommand):
    attendance_id_column = 'attendance_id'
    current_code_column = 'CURRENT_VALID_CODE'
    old_code_column = 'OLD_CODE (before 30-Oct-2026 reset)'

    def add_arguments(self, parser):
        parser.add_argument('csv_file')
        parser.add_argument('--apply', action='store_true', dest='apply_changes')

    def handle(self, *args, **options):
        rows = self._read_csv(options['csv_file'])
        attendances = self._get_attendances(rows)

        # Validate every row before writing anything, so a bad CSV cannot be partly imported.
        missing_ids = [row['attendance_id'] for row in rows if row['attendance_id'] not in attendances]
        if missing_ids:
            raise CommandError(
                'No attendance records found for {0} CSV rows. First IDs: {1}'.format(
                    len(missing_ids), ', '.join(map(str, missing_ids[:10]))
                )
            )

        conflicts = []
        rows_to_update = []
        already_imported = 0
        current_code_mismatches = 0

        for row in rows:
            attendance = attendances[row['attendance_id']]
            old_code = row['old_code']

            if attendance.alt_password and attendance.alt_password != old_code:
                conflicts.append(row['attendance_id'])
                continue

            # Keep the current certificate code intact; only preserve the pre-reset code in alt_password.
            if (attendance.password and row['current_code'] and attendance.password != row['current_code']):
                current_code_mismatches += 1

            if attendance.alt_password == old_code:
                already_imported += 1
            else:
                attendance.alt_password = old_code
                rows_to_update.append(attendance)

        if conflicts:
            raise CommandError(
                'alt_password already has a different value for {0} rows. No changes made. '
                'First attendance IDs: {1}'.format(
                    len(conflicts), ', '.join(map(str, conflicts[:10]))
                )
            )

        self.stdout.write('CSV rows: {0}'.format(len(rows)))
        self.stdout.write('Alternate codes to add: {0}'.format(len(rows_to_update)))
        self.stdout.write('Already imported: {0}'.format(already_imported))
        self.stdout.write('Current password differs from CURRENT_VALID_CODE: {0}'.format(
            current_code_mismatches
        ))

        if not options['apply_changes']:
            self.stdout.write('Dry run only; use --apply to save the alternate codes.')
            return

        with transaction.atomic():
            for attendance in rows_to_update:
                attendance.save(update_fields=['alt_password'])

        self.stdout.write(self.style.SUCCESS(
            'Imported {0} alternate certificate codes.'.format(len(rows_to_update))
        ))

    def _read_csv(self, csv_file):
        try:
            source = open(csv_file, 'r', encoding='utf-8-sig', newline='')
        except (IOError, OSError) as error:
            raise CommandError('Could not open {0}: {1}'.format(csv_file, error))

        rows = []
        seen_ids = set()
        seen_old_codes = set()

        with source:
            reader = csv.DictReader(source)
            required_columns = {
                self.attendance_id_column,
                self.current_code_column,
                self.old_code_column,
            }
            if not reader.fieldnames or not required_columns.issubset(set(reader.fieldnames)):
                raise CommandError(
                    'CSV must contain columns: {0}'.format(', '.join(sorted(required_columns)))
                )

            for line_number, csv_row in enumerate(reader, start=2):
                try:
                    attendance_id = int((csv_row.get(self.attendance_id_column) or '').strip())
                except (TypeError, ValueError):
                    raise CommandError('Invalid attendance_id on CSV line {0}.'.format(line_number))

                old_code = (csv_row.get(self.old_code_column) or '').strip()
                current_code = (csv_row.get(self.current_code_column) or '').strip()
                if not old_code:
                    raise CommandError('Missing old code on CSV line {0}.'.format(line_number))
                if len(old_code) > 100:
                    raise CommandError('Old code exceeds 100 characters on line {0}.'.format(line_number))
                if attendance_id in seen_ids:
                    raise CommandError('Duplicate attendance_id {0} in CSV.'.format(attendance_id))
                if old_code in seen_old_codes:
                    raise CommandError('Duplicate old certificate code in CSV: {0}'.format(old_code))

                seen_ids.add(attendance_id)
                seen_old_codes.add(old_code)
                rows.append({
                    'attendance_id': attendance_id,
                    'old_code': old_code,
                    'current_code': current_code,
                })

        if not rows:
            raise CommandError('CSV contains no data rows.')
        return rows

    def _get_attendances(self, rows):
        ids = [row['attendance_id'] for row in rows]
        attendances = {}

        # Batch IDs to keep SQL queries within database parameter limits.
        for start in range(0, len(ids), 500):
            attendances.update(TestAttendance.objects.in_bulk(ids[start:start + 500]))

        return attendances
