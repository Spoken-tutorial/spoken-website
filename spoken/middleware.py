from django.middleware.common import CommonMiddleware


class SlashFirst(CommonMiddleware):
    """Completes an address without its last slash before anything else happens, as Django did up to version 1.11.

    Newer versions do it only after the page was not found, and then the table of old addresses (django_redirect) comes
    first: /statistics/training, for example, would lead somewhere else than /statistics/training/.
    """

    def process_request(self, request):
        response = super().process_request(request)
        if response is None and self.should_redirect_with_slash(request):
            response = self.response_redirect_class(self.get_full_path_with_slash(request))
        return response
