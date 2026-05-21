from rest_framework import status, views
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from apps.tasks.models import Task
from apps.notifications.utils import send_notification
from .models import TaskComment
from .serializers import TaskCommentSerializer


class TaskCommentListCreateView(views.APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, task_id):
        try:
            task = Task.objects.get(pk=task_id)
        except Task.DoesNotExist:
            return Response({'detail': 'Task not found.'}, status=status.HTTP_404_NOT_FOUND)
            
        # Ensure user has access to this task
        is_member = task.memberships.filter(user=request.user, invitation_status='ACCEPTED').exists()
        if request.user.role != 'ADMIN' and task.created_by != request.user and not is_member:
            return Response({'detail': 'Access denied.'}, status=status.HTTP_403_FORBIDDEN)
            
        comments = task.comments.all().order_by('created_at')
        serializer = TaskCommentSerializer(comments, many=True)
        return Response(serializer.data)

    def post(self, request, task_id):
        try:
            task = Task.objects.get(pk=task_id)
        except Task.DoesNotExist:
            return Response({'detail': 'Task not found.'}, status=status.HTTP_404_NOT_FOUND)
            
        # Ensure user has access to this task
        is_member = task.memberships.filter(user=request.user, invitation_status='ACCEPTED').exists()
        if request.user.role != 'ADMIN' and task.created_by != request.user and not is_member:
            return Response({'detail': 'Access denied.'}, status=status.HTTP_403_FORBIDDEN)
            
        comment_text = request.data.get('comment')
        if not comment_text:
            return Response({'detail': 'Comment content cannot be empty.'}, status=status.HTTP_400_BAD_REQUEST)
            
        comment = TaskComment.objects.create(
            task=task,
            user=request.user,
            comment=comment_text
        )
        
        # Trigger notification to all other accepted task members
        notify_users = set()
        if task.created_by:
            notify_users.add(task.created_by)
        for membership in task.memberships.filter(invitation_status='ACCEPTED'):
            if membership.user:
                notify_users.add(membership.user)
                
        # Exclude the commentator themselves
        notify_users.discard(request.user)
        
        for user in notify_users:
            send_notification(
                user=user,
                title=f"New Comment on '{task.title}'",
                message=f"{request.user.first_name or request.user.email} commented: \"{comment_text[:60]}...\"",
                type="COMMENT_ADDED",
                send_email=True
            )
            
        return Response(TaskCommentSerializer(comment).data, status=status.HTTP_201_CREATED)
