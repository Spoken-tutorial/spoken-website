import csv

from django.core.management.base import BaseCommand, CommandError

from events.models import TestAttendance


class Command(BaseCommand):
    attendance_id_column = 'attendance_id'
    code_columns = (
        'CURRENT_VALID_CODE',
        'OLD_CODE (before 30-Oct-2026 reset)',
        'NEW_CODE (issued after reset)',
    )

    def add_arguments(self, parser):
        # Accept several CSV exports in one run, such as the 2, 3a and 3b files.
        parser.add_argument('csv_files', nargs='+')

    def handle(self, *args, **options):
        total_rows = 0
        mismatched_rows = 0

        for csv_path in options['csv_files']:
            rows = self._read_csv(csv_path)
            total_rows += len(rows)
            records_by_id = self._get_attendances(rows)

            self.stdout.write('Checking {0} ({1} rows)'.format(csv_path, len(rows)))
            file_mismatches = 0

            for row in rows:
                attendance = records_by_id.get(row['attendance_id'])
                if attendance is None:
                    reason = 'attendance row not found'
                else:
                    saved_codes = (attendance.password, attendance.alt_password)
                    missing_codes = [
                        row[column]
                        for column in self.code_columns
                        if row[column] and row[column] not in saved_codes
                    ]
                    if not missing_codes:
                        continue
                    reason = 'code(s) not found in password or alt_password: {0}'.format(
                        ', '.join(missing_codes)
                    )

                file_mismatches += 1
                mismatched_rows += 1
                self.stdout.write(self.style.ERROR(
                    'Mismatch in {0}, line {1}: {2}. Row: {3}'.format(
                        csv_path, row['line_number'], reason, row['csv_data']
                    )
                ))

            self.stdout.write('Rows with mismatches in this file: {0}'.format(file_mismatches))

        self.stdout.write('Total rows checked: {0}'.format(total_rows))
        if mismatched_rows:
            self.stdout.write(self.style.ERROR('Total rows with mismatches: {0}'.format(mismatched_rows)))
        else:
            self.stdout.write(self.style.SUCCESS('All CSV codes were found on their attendance records.'))

    def _read_csv(self, csv_path):
        try:
            source = open(csv_path, 'r', encoding='utf-8-sig', newline='')
        except (IOError, OSError) as error:
            raise CommandError('Could not open {0}: {1}'.format(csv_path, error))

        rows = []
        seen_ids = set()
        with source:
            reader = csv.DictReader(source)
            required_columns = set((self.attendance_id_column,) + self.code_columns)
            if not reader.fieldnames or not required_columns.issubset(set(reader.fieldnames)):
                raise CommandError(
                    '{0} must contain these columns: {1}'.format(
                        csv_path, ', '.join(sorted(required_columns))
                    )
                )

            for line_number, csv_data in enumerate(reader, start=2):
                try:
                    attendance_id = int((csv_data.get(self.attendance_id_column) or '').strip())
                except (TypeError, ValueError):
                    raise CommandError(
                        'Invalid attendance_id in {0}, line {1}.'.format(csv_path, line_number)
                    )

                if attendance_id in seen_ids:
                    raise CommandError(
                        'Duplicate attendance_id {0} in {1}.'.format(attendance_id, csv_path)
                    )
                seen_ids.add(attendance_id)

                parsed_row = {
                    'attendance_id': attendance_id,
                    'line_number': line_number,
                    'csv_data': csv_data,
                }
                for column in self.code_columns:
                    parsed_row[column] = (csv_data.get(column) or '').strip()
                rows.append(parsed_row)

        if not rows:
            raise CommandError('{0} contains no data rows.'.format(csv_path))
        return rows

    def _get_attendances(self, rows):
        attendance_ids = [row['attendance_id'] for row in rows]
        attendances = {}

        # Use small batches so the query works with databases that limit SQL parameters.
        for start in range(0, len(attendance_ids), 500):
            batch_ids = attendance_ids[start:start + 500]
            attendances.update(TestAttendance.objects.in_bulk(batch_ids))

        return attendances
