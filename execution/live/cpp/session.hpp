// Split one order into smaller trades while replaying a recorded order book.
// The client pauses if the feed breaks. Using the recording's timestamps
// makes each run repeatable, even when we simulate a disconnect.
#pragma once
