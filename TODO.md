# Raidbots Splitter TODO

## High Priority

### 1. Rate Limiting on Job Submission
- [ ] Add delay between job submissions to avoid rate limiting
- [ ] Implement exponential backoff on HTTP 429 responses
- [ ] Consider batch submission with progress indicator

### 2. Verify Gear Splitting Logic
- [ ] Confirm `gear` AND `selected` arrays are both updated correctly
- [ ] Verify Raidbots uses `allGear + selected` for iteration calculation
- [ ] Test edge cases: single item slots, empty slots, dual-slot items
- [ ] Ensure ring/trinket combinations (C(n,2)) are handled correctly

## Medium Priority

### 3. Improve Cookie Handling
- [ ] Better error messages when cookie is expired/invalid
- [ ] Auto-detect tier from cookie (check account status)
- [ ] Cookie validation before starting job submission
- [ ] Consider secure storage instead of plain `.cookie` file

### 4. End-to-End Testing
- [ ] Test full workflow: split → submit → wait → merge
- [ ] Verify merged results match expected best gear
- [ ] Test with different sim sizes and tier limits
- [ ] Test GUI workflow with paste and file input methods
