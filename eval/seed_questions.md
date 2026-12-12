# Seed questions for text-to-SQL evaluation

42 hand-written questions, kept in the author's own wording. Typos and casual phrasing are deliberate robustness tests, so do not correct them. Rules for interpreting each question are in `docs/adr/0002-text-to-sql-evaluation.md`.

## Totals (6)

1. Hours of anime watched this year.
2. Total hours of reading in June and July.
3. Hours of video games played from July until end of the year.
4. How much time did I spend reading manga in September?
5. how long did I spen don manga in july?
6. How much did I readI n jun?

## Title filters (3)

7. How much time did I play Tales of Vesperia?
8. How long did I spend reading 灰と幻想のグリムガル, Vol. 4?
9. How many days did I play somnium files?

## Rankings (6)

10. Top two video games this year.
11. My most played video game from Jun to sept.
12. The four things I read the most the first three months this year.
13. Top 3 media by hours.
14. My top 3 media by days spent immersing.
15. Which are the 4 things I spent the most time reading this year?

## Counts (4)

16. How many different things did I read this year?
17. Howm any days did I play games from july to sept/
18. Number of days spent reading manga this summer
19. Amt of unique games played

## NULL titles (2)

20. Whata re the Top 2 media with a title by hours this year.
21. What are the 3 manga with a recorded name that I spent the most time reading this year

## Explicit date ranges (4)

22. What things did I immerse in during my family vacation from july 21 to july 31st?
23. What was I reading from Feb 4 to Marc 5th
24. What was I reading from Feb 5, 2025 to Feb 24, 2025?
    - The year differs from the current year on purpose, so the seeded databases need reading events in that range.
25. What have I immersed in since August 12th?

## Relative dates (4)

26. What have I read in the past 30 days?
27. How much anime did I watch last week?
28. What is my most immersed source since the start of last month?
29. Number of different titles immersed in during the last 3 months

## Time patterns (3)

30. When am I most likely to play a video game?
31. What day of the week am I immersing the least?
32. Best day of week for immersion

## Comparisons (4)

33. Amoutn of time spend reading this year books vs manga
34. How much have I read this month vs last month?
35. How much more did I watch anime than drama?
36. Did I spend more days reading novels or watching anime

## Averages and extremes (3)

37. Average amount of time per novel reading session
38. Longest immersion session for any kind of reading.
39. What is my average immersion per day on active days

## No-data and unanswerable (3)

40. How many days reading in 2023?
    - No-data question: the seeded databases have no 2023 events, so the expected result is `0`. A count avoids the `NULL`-versus-`0` ambiguity of a `SUM`.
41. What was my favorite book this year?
    - Expected output: `UNANSWERABLE` (no rating column).
42. How many pages did I read in June?
    - Expected output: `UNANSWERABLE` (no page-count column).
