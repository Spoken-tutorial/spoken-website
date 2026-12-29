import os

from compressor.storage import CompressorFileStorage


class CompressedFiles(CompressorFileStorage):
    """Storage of static/CACHE. Many pages have scripts that differ for every visitor, and each one leaves a file behind.

    A file that is still in use gets a new date every time its page is put together (at least once a day, see
    COMPRESS_REBUILD_TIMEOUT). Files that are some days old are therefore not needed any more and can be deleted.
    """

    def exists(self, name):
        found = super().exists(name)
        if found:
            try:
                os.utime(self.path(name))
            except OSError:
                pass
        return found
