"""Uploaded files.

A picture has to be a picture, a document needs one of the endings of its feature, and program files are never accepted.
"""
import logging
import os

from django import forms
from django.core.exceptions import ValidationError
from django.core.files.uploadhandler import FileUploadHandler, SkipFile

logger = logging.getLogger(__name__)

PICTURES = ('jpg', 'jpeg', 'png', 'gif', 'webp')
# what the content may be, whatever the ending says ("MPO" are the photos of many telephones)
PICTURE_FORMATS = ('JPEG', 'MPO', 'PNG', 'GIF', 'WEBP', 'BMP', 'TIFF')

# endings for the parts of a tutorial
TUTORIAL_FILES = {
    'video': ('webm', 'ogv', 'ogg', 'mp4'),
    'slide': ('zip',),
    'code': ('zip',),
    'assignment': ('txt', 'pdf'),
    'additional_material': ('txt', 'pdf', 'zip', 'odt', 'ods', 'odp'),
}

# programs, scripts and web pages: a server or a browser could run them
PROGRAMS = frozenset('''
    php php2 php3 php4 php5 php6 php7 php8 phtml phtm pht phps phar inc cgi fcgi pl pm py pyc pyw rb lua sh bash zsh csh ksh
    asp aspx ashx asmx asa asax cer cdx config jsp jspx jspa jsw jsv jspf war jar do action cfm cfml shtml shtm stm
    html htm xhtml xht xhtm mht mhtml svg svgz js mjs xsl xslt swf hta
    exe dll com bat cmd msi scr pif cpl vbs vbe wsf wsh ps1 psm1 reg lnk so elf bin run deb rpm apk
    htaccess htpasswd ini user
'''.split())


def ending(name):
    """'Photo.JPG' -> 'jpg'; a name that is only an ending ('.htaccess') counts as ending as well."""
    name = os.path.basename(str(name)).rstrip('. ').lower()
    return name.rsplit('.', 1)[1] if '.' in name else ''


def check_ending(upload, endings):
    if ending(upload.name) not in endings:
        raise ValidationError('Not a valid file format. Allowed: %s.' % ', '.join(endings))


def check_picture(upload, endings=PICTURES):
    check_ending(upload, endings)
    picture = forms.ImageField(validators=[]).to_python(upload)      # raises ValidationError if it is not a picture
    if picture.image.format not in PICTURE_FORMATS:
        raise ValidationError('Not a valid file format. Allowed: %s.' % ', '.join(endings))


class NoPrograms(FileUploadHandler):
    """First of settings.FILE_UPLOAD_HANDLERS: a program file never reaches a form, whichever form it is."""

    def new_file(self, *args, **kwargs):
        super().new_file(*args, **kwargs)
        if ending(self.file_name) in PROGRAMS:
            user = getattr(self.request, 'user', None) if self.request is not None else None
            logger.warning('upload refused: ending "%s", address %s, user %s', ending(self.file_name),
                           getattr(self.request, 'path', ''), getattr(user, 'pk', None))
            raise SkipFile()

    def receive_data_chunk(self, raw_data, start):
        return raw_data

    def file_complete(self, file_size):
        return None
