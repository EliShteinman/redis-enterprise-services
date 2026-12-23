from redis_enterprise_services.resources.models import DeletedResource, DeleteResourceInput


def deleted_resource(*, step_input: DeleteResourceInput, already_gone: bool) -> DeletedResource:
    return DeletedResource(uid=step_input.uid, name=step_input.name, already_gone=already_gone)
