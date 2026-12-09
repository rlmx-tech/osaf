"""Candidate reviewer: does the checks a person does before publishing a news report.

For each candidate it asks three questions. Is this a real shark encounter, or a story
that only mentions sharks? Is the event already in OSAF? Is the article a retelling of an
older event? It answers them with the OSAF record and a web search, then a model writes a
verdict that has to cite that evidence.
"""
