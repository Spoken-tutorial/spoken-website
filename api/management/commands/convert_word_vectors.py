from django.core.management.base import BaseCommand

from api import word_vectors


class Command(BaseCommand):
    help = 'Writes the word vectors as numpy files that all processes of the site can share.'

    def handle(self, *args, **options):
        self.stdout.write('%d words written to %s' % (word_vectors.convert(), word_vectors.FOLDER))
