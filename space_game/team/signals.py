from django.db.models.signals import pre_delete
from django.dispatch import receiver

from space_game.team.models import Membership
from space_game.team.models import Section


@receiver(pre_delete, sender=Section, dispatch_uid="team_section_members_to_default")
def move_members_to_default(sender, instance, **kwargs):
    """People who only belonged to a deleted section go to the default one."""
    default = instance.team_page.default_section
    if default is None or default.pk == instance.pk:
        return
    role = default.first_role()
    for membership in instance.memberships.select_related("person"):
        person = membership.person
        if not person.memberships.exclude(section=instance).exists():
            Membership.objects.get_or_create(
                person=person,
                section=default,
                defaults={"role": role},
            )
