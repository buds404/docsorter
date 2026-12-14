import shutil

from docsorter.watcher import InboxWatcher


def test_watcher_waits_for_stable_file_then_processes(pipeline, samples, settings):
    watcher = InboxWatcher(pipeline, settings.inbox, interval_s=0)
    shutil.copyfile(samples["receipt_coffee.pdf"], settings.inbox / "r.pdf")
    assert watcher.scan_once() == 0  # first sighting: wait until size is stable
    assert watcher.scan_once() == 1
    assert watcher.scan_once() == 0  # already handled
    assert pipeline.db.stats()["by_type"] == {"receipt": 1}
