"""Legacy protocol wording still resolves to the shared conversational copy."""
from syncplayer import i18n

def test_legacy_error_aliases_are_localized_in_both_languages():
    original=i18n.language
    try:
        for language in ('en','fa'):
            i18n.set_language(language)
            for value,key in [('The room is full','the_room_is_full_c24ebd'),('Voice connection failed','voice_unavailable'),('Enter a display name (up to 40 characters)','name_required')]:
                assert i18n.error_text(value)==i18n.tr(key)
            # Already-localized messages must not turn into a generic error.
            assert i18n.error_text(i18n.tr('display_name_needed'))==i18n.tr('display_name_needed')
            assert i18n.error_text('unrecognized transport diagnostic')==i18n.tr('request_failed_please_try_again_a560bb')
    finally:i18n.set_language(original)

def test_room_error_codes_keep_their_meaning_after_copy_changes():
    original=i18n.language
    try:
        i18n.set_language('fa')
        assert i18n.error_text('anything','request_expired')==i18n.tr('your_join_request_timed_out_89123f')
        assert i18n.tr('join_request_message','Arman').startswith('Arman')
        for entry in i18n.CATALOG.values():
            assert isinstance(entry['en'],str) and isinstance(entry['fa'],str)
            assert all(isinstance(a,str) for a in entry.get('aliases',[]))
    finally:i18n.set_language(original)
