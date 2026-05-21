from django.utils import timezone
from django.db.models import Q
from rest_framework import status, views
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from apps.users.models import User
from apps.notifications.utils import send_notification
from apps.activity_logs.models import ActivityLog
from .models import Task, TaskMember
from .serializers import TaskSerializer, TaskCreateUpdateSerializer, TaskMemberSerializer


class TaskCreateView(views.APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = TaskCreateUpdateSerializer(data=request.data)
        if serializer.is_valid():
            task = serializer.save(created_by=request.user)
            
            # Log Activity
            ActivityLog.objects.create(
                user=request.user,
                action="TASK_CREATED",
                details=f"Created task '{task.title}'"
            )
            
            # Send Notification to Creator
            send_notification(
                user=request.user,
                title="Task Created Successfully",
                message=f"You successfully created the task '{task.title}'.",
                type="TASK_CREATED",
                send_email=False
            )
            
            return Response(TaskSerializer(task).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class TaskListView(views.APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        
        # Admin can view all tasks, standard users only view tasks they created or are members of
        if user.role == 'ADMIN':
            queryset = Task.objects.all()
        else:
            queryset = Task.objects.filter(
                Q(created_by=user) | Q(memberships__user=user)
            ).distinct()

        # 1. Search filter
        search_query = request.query_params.get('search')
        if search_query:
            queryset = queryset.filter(
                Q(title__icontains=search_query) | Q(description__icontains=search_query)
            )

        # 2. Status filter
        status_query = request.query_params.get('status')
        if status_query:
            queryset = queryset.filter(status=status_query)

        # 3. Priority filter
        priority_query = request.query_params.get('priority')
        if priority_query:
            queryset = queryset.filter(priority=priority_query)

        # 4. Sorting
        sort_by = request.query_params.get('sort_by', '-created_at')
        if sort_by in ['created_at', '-created_at', 'due_date', '-due_date', 'priority', '-priority']:
            queryset = queryset.order_by(sort_by)
        else:
            queryset = queryset.order_by('-created_at')

        # 5. Pagination
        paginator = self.paginator if hasattr(self, 'paginator') else None
        if not paginator:
            from rest_framework.pagination import PageNumberPagination
            paginator = PageNumberPagination()
            
        page = paginator.paginate_queryset(queryset, request, view=self)
        if page is not None:
            serializer = TaskSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)

        serializer = TaskSerializer(queryset, many=True)
        return Response(serializer.data)


class TaskDetailView(views.APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, pk, user):
        try:
            task = Task.objects.get(pk=pk)
            # Permission check: admin OR creator OR assigned member
            if user.role == 'ADMIN' or task.created_by == user or task.memberships.filter(user=user).exists():
                return task
            return None
        except Task.DoesNotExist:
            return None

    def get(self, request, id):
        task = self.get_object(id, request.user)
        if not task:
            return Response({'detail': 'Task not found or access denied.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(TaskSerializer(task).data)

    def put(self, request, id):
        task = self.get_object(id, request.user)
        if not task:
            return Response({'detail': 'Task not found or access denied.'}, status=status.HTTP_404_NOT_FOUND)
            
        # Standard user check: only creator or admin can update task settings
        if request.user.role != 'ADMIN' and task.created_by != request.user:
            return Response({'detail': 'Only the task creator or admin can edit this task.'}, status=status.HTTP_403_FORBIDDEN)

        serializer = TaskCreateUpdateSerializer(task, data=request.data, partial=True)
        if serializer.is_valid():
            old_status = task.status
            updated_task = serializer.save()
            
            # Log Activity
            ActivityLog.objects.create(
                user=request.user,
                action="TASK_UPDATED",
                details=f"Updated task '{updated_task.title}'"
            )
            
            # Trigger updates
            new_status = updated_task.status
            if old_status != new_status:
                self.trigger_status_notifications(updated_task, old_status, new_status, request.user)
            else:
                self.trigger_update_notifications(updated_task, request.user)

            return Response(TaskSerializer(updated_task).data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, id):
        task = self.get_object(id, request.user)
        if not task:
            return Response({'detail': 'Task not found or access denied.'}, status=status.HTTP_404_NOT_FOUND)
            
        # Permission check: only creator or admin can delete
        if request.user.role != 'ADMIN' and task.created_by != request.user:
            return Response({'detail': 'Only the task creator or admin can delete this task.'}, status=status.HTTP_403_FORBIDDEN)
            
        title = task.title
        task.delete()
        
        # Log Activity
        ActivityLog.objects.create(
            user=request.user,
            action="TASK_DELETED",
            details=f"Deleted task '{title}'"
        )
        
        return Response({'message': f"Task '{title}' successfully deleted."}, status=status.HTTP_200_OK)

    def trigger_status_notifications(self, task, old_status, new_status, modifier):
        notify_users = set()
        if task.created_by:
            notify_users.add(task.created_by)
        for membership in task.memberships.filter(invitation_status='ACCEPTED'):
            if membership.user:
                notify_users.add(membership.user)
                
        # Exclude modifier
        notify_users.discard(modifier)
        
        type_str = "TASK_COMPLETED" if new_status == "COMPLETED" else "TASK_UPDATED"
        title_str = f"Task Completed: {task.title}" if new_status == "COMPLETED" else f"Task Status Updated: {task.title}"
        msg_str = f"The status of task '{task.title}' was changed from {old_status} to {new_status} by {modifier.email}."
        
        for user in notify_users:
            send_notification(
                user=user,
                title=title_str,
                message=msg_str,
                type=type_str,
                send_email=True
            )

    def trigger_update_notifications(self, task, modifier):
        notify_users = set()
        if task.created_by:
            notify_users.add(task.created_by)
        for membership in task.memberships.filter(invitation_status='ACCEPTED'):
            if membership.user:
                notify_users.add(membership.user)
                
        notify_users.discard(modifier)
        
        for user in notify_users:
            send_notification(
                user=user,
                title=f"Task Updated: {task.title}",
                message=f"The details of task '{task.title}' were updated by {modifier.email}.",
                type="TASK_UPDATED",
                send_email=True
            )


class TaskStatusPatchView(views.APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, id):
        user = request.user
        try:
            task = Task.objects.get(pk=id)
        except Task.DoesNotExist:
            return Response({'detail': 'Task not found.'}, status=status.HTTP_404_NOT_FOUND)
            
        # Ensure user is member or creator or admin
        is_member = task.memberships.filter(user=user, invitation_status='ACCEPTED').exists()
        if user.role != 'ADMIN' and task.created_by != user and not is_member:
            return Response({'detail': 'Access denied.'}, status=status.HTTP_403_FORBIDDEN)
            
        new_status = request.data.get('status')
        if not new_status or new_status not in dict(Task.STATUS_CHOICES):
            return Response({'detail': 'Valid status parameter is required.'}, status=status.HTTP_400_BAD_REQUEST)
            
        old_status = task.status
        task.status = new_status
        task.save()
        
        # Log Activity
        ActivityLog.objects.create(
            user=user,
            action="TASK_STATUS_CHANGED",
            details=f"Changed status of task '{task.title}' to {new_status}"
        )
        
        # Trigger Notifications
        TaskDetailView().trigger_status_notifications(task, old_status, new_status, user)
        
        return Response(TaskSerializer(task).data, status=status.HTTP_200_OK)


class TaskInviteTeammateView(views.APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, id):
        user = request.user
        try:
            task = Task.objects.get(pk=id)
        except Task.DoesNotExist:
            return Response({'detail': 'Task not found.'}, status=status.HTTP_404_NOT_FOUND)
            
        # Only creator or admin can invite teammates
        if user.role != 'ADMIN' and task.created_by != user:
            return Response({'detail': 'Only the task creator or admin can invite teammates.'}, status=status.HTTP_403_FORBIDDEN)
            
        email = request.data.get('email')
        if not email:
            return Response({'detail': 'Teammate email is required.'}, status=status.HTTP_400_BAD_REQUEST)
            
        # Check if already invited / added
        if task.memberships.filter(Q(invited_email=email) | Q(user__email=email)).exists():
            return Response({'detail': 'This user has already been invited or added to this task.'}, status=status.HTTP_400_BAD_REQUEST)
            
        # Check if user already registered
        try:
            invited_user = User.objects.get(email=email)
            membership = TaskMember.objects.create(
                task=task,
                user=invited_user,
                invited_email=email,
                invitation_status='PENDING'
            )
            
            # Send Notification
            send_notification(
                user=invited_user,
                title=f"Task Assignment Invitation: {task.title}",
                message=f"You have been invited by {user.email} to join the task '{task.title}'.",
                type="TASK_ASSIGNED",
                send_email=True
            )
            
        except User.DoesNotExist:
            # Create a pending invite without linked user
            membership = TaskMember.objects.create(
                task=task,
                user=None,
                invited_email=email,
                invitation_status='PENDING'
            )
            
            # Send an invitation email requesting them to sign up
            from django.core.mail import send_mail
            from django.conf import settings
            
            subject = f"Invitation to Collaborate: {task.title}"
            reg_link = "http://localhost:3000/register"
            message = f"Hello,\n\nYou have been invited by {user.email} to collaborate on the task '{task.title}' on Task Manager.\n\nDescription: {task.description or 'No description'}\nDue Date: {task.due_date.strftime('%Y-%m-%d') if task.due_date else 'None'}\n\nPlease register at {reg_link} using this email address ({email}) to join the team and access the task details!\n\nBest,\nTask Manager Team"
            
            try:
                send_mail(
                    subject,
                    message,
                    settings.EMAIL_HOST_USER if settings.EMAIL_HOST_USER else 'noreply@taskmanager.com',
                    [email],
                    fail_silently=False,
                )
            except Exception as e:
                logger.error(f"Failed to send registration invite email: {str(e)}")

        # Log Activity
        ActivityLog.objects.create(
            user=user,
            action="TEAMMATE_INVITED",
            details=f"Invited teammate '{email}' to join task '{task.title}'"
        )
        
        return Response(TaskMemberSerializer(membership).data, status=status.HTTP_201_CREATED)


class TaskMembersListView(views.APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, id):
        try:
            task = Task.objects.get(pk=id)
        except Task.DoesNotExist:
            return Response({'detail': 'Task not found.'}, status=status.HTTP_404_NOT_FOUND)
            
        # Ensure access permission
        if request.user.role != 'ADMIN' and task.created_by != request.user and not task.memberships.filter(user=request.user).exists():
            return Response({'detail': 'Access denied.'}, status=status.HTTP_403_FORBIDDEN)
            
        memberships = task.memberships.all()
        return Response(TaskMemberSerializer(memberships, many=True).data)


class TaskInvitationRespondView(views.APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request):
        user = request.user
        member_id = request.data.get('task_member_id')
        response = request.data.get('response') # 'ACCEPTED' or 'REJECTED'
        
        if not member_id or not response or response not in ['ACCEPTED', 'REJECTED']:
            return Response({'detail': 'Valid task_member_id and response (ACCEPTED/REJECTED) are required.'}, status=status.HTTP_400_BAD_REQUEST)
            
        try:
            membership = TaskMember.objects.get(pk=member_id)
        except TaskMember.DoesNotExist:
            return Response({'detail': 'Invitation not found.'}, status=status.HTTP_404_NOT_FOUND)
            
        # Secure checks: ensure invitation belongs to this user or matches user email
        if membership.user != user and membership.invited_email != user.email:
            return Response({'detail': 'This invitation does not belong to you.'}, status=status.HTTP_403_FORBIDDEN)
            
        # If user was unlinked (registered later), link them now
        if not membership.user:
            membership.user = user
            
        membership.invitation_status = response
        if response == 'ACCEPTED':
            membership.joined_at = timezone.now()
        membership.save()
        
        # Log Activity
        ActivityLog.objects.create(
            user=user,
            action="INVITATION_RESPONDED",
            details=f"Responded {response} to task '{membership.task.title}'"
        )
        
        # Send Notification to Creator
        if membership.task.created_by:
            send_notification(
                user=membership.task.created_by,
                title=f"Invitation {response.capitalize()}",
                message=f"{user.email} has {response.lower()} your invitation to join '{membership.task.title}'.",
                type="INVITATION_SENT",
                send_email=True
            )
            
        return Response(TaskMemberSerializer(membership).data, status=status.HTTP_200_OK)
