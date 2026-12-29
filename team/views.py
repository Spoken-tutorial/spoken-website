

# Third Party Stuff
from django.contrib.auth.models import User
from django.http import Http404
from django.views.generic import ListView

# The page is public and shows names and pictures: only the teams of its menu, not every group (students, organisers, ...)
TEAMS = ('creation-team', 'resource person', 'technical-team', 'quality-team', 'external-contributor', 'admin-team',
         'contributor', 'domain-reviewer', 'quality-reviewer')


class TeamListView(ListView):
    queryset = None
    paginate_by = 100

    def dispatch(self, *args, **kwargs):
        self.type = kwargs['role']
        if self.type.lower() not in TEAMS:
            raise Http404
        print((self.type))

        if self.type == 'Creation-Team':
            self.queryset = User.objects.filter(
                groups__name__in=['Contributor', 'Quality-Reviewers', 'Animation-Team']).order_by('first_name')
        else:
            self.queryset = User.objects.filter(groups__name=kwargs['role']).order_by('first_name')

        return super(TeamListView, self).dispatch(*args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super(TeamListView, self).get_context_data(**kwargs)
        context['role'] = self.type
        return context
