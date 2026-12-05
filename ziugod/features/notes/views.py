from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db import transaction
from django.db.models import Max, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.cache import add_never_cache_headers
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods, require_safe

from core import config
from core.markdown.tags import tag_key
from core.tools import SAVED_COOKIE
from features.vault.keys import current_key
from features.vault.notes import open_note, sealed_tags, store_note
from features.vault.views import with_next

from .forms import NoteForm, StatusForm
from .models import Note, Profile, tag_counts

# Editable in core/config.py (or via environment variables).
NOTES_PER_PAGE = config.NOTES_PER_PAGE


def _paginate(request, queryset):
    """Paginate `queryset` and return the template context for the note list.

    Invalid or out-of-range pages raise Http404. An empty queryset is valid
    (page 1 with no items).
    """
    paginator = Paginator(queryset, NOTES_PER_PAGE)

    try:
        page_obj = paginator.page(request.GET.get("page", 1))
    except (PageNotAnInteger, EmptyPage):
        raise Http404("Page not found.") from None

    return {
        "notes": page_obj,
        "page_obj": page_obj,
        "paginator": paginator,
        "page_range": paginator.get_elided_page_range(
            page_obj.number,
            on_each_side=config.PAGINATION_ON_EACH_SIDE,
            on_ends=config.PAGINATION_ON_ENDS,
        ),
    }


def _saved(response, draft: str):
    """Tell the browser the note is stored, so it drops its draft (drafts.js)."""
    if config.DRAFTS_ENABLED:
        response.set_cookie(
            SAVED_COOKIE,
            draft,
            max_age=300,
            secure=settings.SESSION_COOKIE_SECURE,
            samesite="Lax",
        )
    return response


def _listing(user):
    """The notes `user` can see, as the lists show them. `content` can be large,
    so it is left out."""
    return (
        Note.objects.visible_to(user)
        .select_related("author")
        .only(
            "title",
            "title_cipher",
            "created_at",
            "is_private",
            "author",
            "author__username",
        )
        .order_by("-created_at", "-pk")
    )


def _render_list(request, template: str, context: dict):
    """A page listing notes. Private titles are opened for their author (or
    shown as locked), and a page showing any is not kept in caches."""
    page = context["page_obj"]
    page.object_list = list(page.object_list)
    for note in page.object_list:
        if note.sealed:
            open_note(note, current_key(request), content=False)
    response = render(request, template, context)
    if any(note.is_private for note in page.object_list):
        add_never_cache_headers(response)
    return response


def _locked(request):
    """Send the author to unlock their vault, then back here."""
    return redirect(with_next("vault_unlock", request.get_full_path()))


def _own_sealed_tags(request) -> dict[int, list[str]]:
    """The tags of the visitor's encrypted notes, if their vault is open."""
    if not request.user.is_authenticated:
        return {}
    return sealed_tags(request.user, current_key(request))


def _tag_suggestions(request):
    """Tags the editor offers while a "#" is typed."""
    if not config.TAG_SUGGESTIONS:
        return []
    sealed = _own_sealed_tags(request).values()
    tags = tag_counts(request.user, config.TAG_SUGGESTIONS, sealed)
    return [tag["name"] for tag in tags]


@require_safe
def index(request):
    context = _paginate(request, _listing(request.user))
    sealed = {}
    if config.TAG_CLOUD_ENABLED:
        sealed = _own_sealed_tags(request)
        tags = tag_counts(request.user, config.TAG_CLOUD_SIZE, sealed.values())
        context["tags"] = sorted(tags, key=lambda tag: tag["name"])
    response = _render_list(request, "notes/index.html", context)
    if any(sealed.values()):
        add_never_cache_headers(response)
    return response


@login_required
@never_cache
@require_safe
def tag(request, name):
    """The visitor's own notes filed under a tag, the encrypted ones included
    while their vault is open. Other people's tags cannot be searched."""
    key = tag_key(name)
    if not key:
        raise Http404("Not a tag.")
    sealed = _own_sealed_tags(request)
    filed = Note.tags.through.objects.filter(tag__name=key).values("note_id")
    encrypted = [pk for pk, names in sealed.items() if key in names]
    notes = _listing(request.user).filter(
        Q(pk__in=filed) | Q(pk__in=encrypted), author=request.user
    )
    context = _paginate(request, notes)
    context["tag"] = key
    context["locked"] = (
        current_key(request) is None
        and Note.objects.filter(
            author=request.user, title_cipher__isnull=False
        ).exists()
    )
    return _render_list(request, "notes/tag.html", context)


@require_safe
def profile(request, username):
    """Public profile: basic account info and the user's notes (paginated).

    Only public data is exposed (username, join date, notes); never the e-mail.
    """
    profile_user = get_object_or_404(
        get_user_model().objects.select_related("profile"),
        username=username,
        is_active=True,
    )
    # No Profile row means no status (there is no default value).
    profile_row = getattr(profile_user, "profile", None)

    visible = Note.objects.visible_to(request.user).filter(author=profile_user)
    notes = visible.only(
        "title", "title_cipher", "created_at", "is_private", "author"
    ).order_by("-created_at", "-pk")
    context = _paginate(request, notes)
    context.update(
        {
            "profile_user": profile_user,
            "status": profile_row.status if profile_row else None,
            "status_updated_at": profile_row.updated_at if profile_row else None,
            "last_note_at": visible.aggregate(last=Max("created_at"))["last"],
            "is_own_profile": request.user.pk == profile_user.pk,
        }
    )
    return _render_list(request, "notes/profile.html", context)


@login_required
@require_http_methods(["GET", "HEAD", "POST"])
def edit_status(request):
    """Set, update or clear the status of the logged-in user.

    There is no username in the URL on purpose: this always acts on
    request.user, so nobody can change another user's status.
    """
    current = Profile.objects.filter(user=request.user).first()

    if request.method == "POST":
        form = StatusForm(request.POST)

        if form.is_valid():
            status = form.cleaned_data["status"]

            if status:
                Profile.objects.update_or_create(
                    user=request.user, defaults={"status": status}
                )
            else:
                Profile.objects.filter(user=request.user).delete()

            return redirect("profile", username=request.user.get_username())
    else:
        form = StatusForm(initial={"status": current.status if current else ""})

    return render(
        request, "notes/edit_status.html", {"form": form, "has_status": bool(current)}
    )


@sensitive_variables()
def _validate_and_store(form, key):
    """The saved note, or None if the form is not valid.

    One transaction, so that of two saves made at the same moment the second one
    sees the title of the first.
    """
    with transaction.atomic():
        if not form.is_valid():
            return None
        return store_note(form.save(commit=False), key)


@login_required
@never_cache
@sensitive_post_parameters("title", "content")
@require_http_methods(["GET", "HEAD", "POST"])
@sensitive_variables()
def create_note(request):
    if request.method == "POST":
        key = current_key(request)
        form = NoteForm(request.POST, instance=Note(author=request.user), key=key)
        note = _validate_and_store(form, key)

        if note:
            return _saved(redirect("read_note", note_pk=note.pk), "new")
    else:
        form = NoteForm()

    context = {"form": form, "tag_suggestions": _tag_suggestions(request)}
    return render(request, "notes/create_note.html", context)


@require_safe
def read_note(request, note_pk):
    # A private note of someone else answers 404, as if it did not exist.
    note = get_object_or_404(
        Note.objects.visible_to(request.user).select_related("author"), pk=note_pk
    )
    if note.sealed and not open_note(note, current_key(request)):
        return _locked(request)
    context = {
        "note": note,
        "is_author": request.user == note.author,
    }
    response = render(request, "notes/read_note.html", context)
    if note.is_private:
        add_never_cache_headers(response)
    return response


def _get_owned_note_or_403(request, note_pk):
    """Return the note if the current user is its author, else raise 403."""
    note = get_object_or_404(Note.objects.visible_to(request.user), pk=note_pk)

    if note.author_id != request.user.pk:  # type: ignore[attr-defined]
        raise PermissionDenied("You are not the author of this note.")

    return note


@login_required
@never_cache
@sensitive_post_parameters("title", "content")
@require_http_methods(["GET", "HEAD", "POST"])
@sensitive_variables()
def update_note(request, note_pk):
    note = _get_owned_note_or_403(request, note_pk)
    key = current_key(request)
    # Editing an encrypted note, or making it public, needs it open.
    if note.sealed and not open_note(note, key):
        return _locked(request)

    if request.method == "POST":
        form = NoteForm(request.POST, instance=note, key=key)
        stored = _validate_and_store(form, key)

        if stored:
            return _saved(redirect("read_note", note_pk=stored.pk), str(stored.pk))
    else:
        form = NoteForm(instance=note, key=key)

    context = {
        "form": form,
        "note": note,
        "tag_suggestions": _tag_suggestions(request),
    }
    return render(request, "notes/update_note.html", context)


@login_required
@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def delete_note(request, note_pk):
    note = _get_owned_note_or_403(request, note_pk)

    if request.method == "POST":
        note.delete()

        return redirect("index")

    # Deleting needs no key; while locked the note is shown as such.
    if note.sealed:
        open_note(note, current_key(request))
    return render(request, "notes/delete_note.html", {"note": note})
