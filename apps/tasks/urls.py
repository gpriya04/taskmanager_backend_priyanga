from django.urls import path
from .views import (
    TaskCreateView, TaskListView, TaskDetailView,
    TaskStatusPatchView, TaskInviteTeammateView,
    TaskMembersListView, TaskInvitationRespondView
)
from apps.comments.views import TaskCommentListCreateView

urlpatterns = [
    # Core Tasks
    path('create', TaskCreateView.as_view(), name='task-create'),
    path('', TaskListView.as_view(), name='task-list'),
    path('<int:id>', TaskDetailView.as_view(), name='task-detail'),
    path('<int:id>/status', TaskStatusPatchView.as_view(), name='task-status-patch'),
    
    # Comments
    path('<int:task_id>/comments', TaskCommentListCreateView.as_view(), name='task-comments'),
    
    # Invitations & Members
    path('<int:id>/invite', TaskInviteTeammateView.as_view(), name='task-invite'),
    path('<int:id>/members', TaskMembersListView.as_view(), name='task-members'),
    path('invitation/respond', TaskInvitationRespondView.as_view(), name='task-invitation-respond'),
]
