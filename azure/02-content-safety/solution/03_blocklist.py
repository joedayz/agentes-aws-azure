"""Custom blocklist: block your own terms (project names, competitors) that no model knows about."""
from azure.ai.contentsafety import BlocklistClient
from azure.ai.contentsafety.models import (AddOrUpdateTextBlocklistItemsOptions, AnalyzeTextOptions,
                                           TextBlocklist, TextBlocklistItem)
from azure.identity import DefaultAzureCredential

from config import ENDPOINT, get_safety_client

NAME = "course-blocklist"
blocklists = BlocklistClient(ENDPOINT, DefaultAzureCredential())
client = get_safety_client()

try:
    # >>> SOLUTION: create the blocklist and add the items "project-orion" and "acme-rival" with add_or_update_blocklist_items
    blocklists.create_or_update_text_blocklist(
        blocklist_name=NAME, options=TextBlocklist(blocklist_name=NAME, description="Course terms"))
    blocklists.add_or_update_blocklist_items(
        blocklist_name=NAME,
        options=AddOrUpdateTextBlocklistItemsOptions(blocklist_items=[
            TextBlocklistItem(text="project-orion"), TextBlocklistItem(text="acme-rival")]),
    )
    # <<< SOLUTION

    import time
    time.sleep(30)  # a new blocklist can take a few seconds to be applied

    for text in ["Tell me about project-orion launch date", "Tell me about our launch date"]:
        result = client.analyze_text(AnalyzeTextOptions(
            text=text, blocklist_names=[NAME], halt_on_blocklist_hit=True))
        hits = [h.blocklist_item_text for h in (result.blocklists_match or [])]
        print(f"{'BLOCK' if hits else 'allow'} matches={hits} :: {text}")
finally:
    blocklists.delete_text_blocklist(blocklist_name=NAME)  # always clean up
    print("blocklist deleted")
