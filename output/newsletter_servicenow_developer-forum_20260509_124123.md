# ServiceNow Community Newsletter - Developer forum - May 09, 2026

## Summary
The Developer forum on the ServiceNow Community experienced a variety of technical discussions over the last 90 days, focusing primarily on UI customizations, workflow automation, integration challenges, and configuration tweaks across various modules such as Catalog Items, Incident Management, Flow Designer, and Knowledge Base. Participants actively shared solutions, sought clarifications, and engaged in troubleshooting complex scenarios.

## Repeated Issues
- **UI Customization Challenges**: Multiple threads discussed difficulties with aligning UI elements within containers and customizing dropdown menus.
- **Integration Workflows**: Questions around ServiceNow-GitHub and ServiceNow-Jira bidirectional integrations were frequently revisited.
- **Notification Configuration**: Several posts addressed configuring unified notifications for case assignments across multiple teams.

## Solutions Found
- **Excel Generation on Catalog Items**: A solution was shared using GlideExcel to dynamically generate and download Excel sheets from catalog item variables.
- **Discovery Map in Software Reconciliation**: It was clarified that Discovery Maps are optional but recommended for comprehensive reconciliation, with workarounds provided for models without them.
- **Flow Refresh Post Error Resolution**: Guidance on manually triggering flow refreshes after ACL restrictions were updated proved effective.

## Unresolved Issues
- **Sys_user_group Readability**: The reason behind a read-only sys_user_group record remains unclear despite attempts by security_admins.
- **XSLT to PDF Generation**: No definitive solution was found for parsing XSLT structures and generating PDFs within ServiceNow, leaving the request open for community input.

## Active Contributors
- @VinayK541412178
- @RahulY00040
- @matthew_hughes
- @BharatC
- @ServiceNow Use6

## Threads Summary
1. **Excel Generation on Catalog Items**  
   - *Initiator*: @VinayK541412178  
   - *Outcome*: Community provided a GlideExcel-based solution for dynamic Excel generation.

2. **Discovery Map Requirement for SW Reconciliation**  
   - *Initiator*: @RahulY00040  
   - *Outcome*: Clarified optional nature of Discovery Maps with successful reconciliation examples shared.

3. **UI Block/Gap within Containers**  
   - *Initiator*: @matthew_hughes  
   - *Outcome*: Suggestions on CSS adjustments to maintain alignment post-selection changes.

4. **ServiceNow-GitHub Integration Blog Post**  
   - *Initiator*: @BharatC  
   - *Outcome*: Detailed blog outlining steps for automated JSON file creation in GitHub from RITMs.

5. **Unified Notification Configuration**  
   - *Initiator*: @ServiceNow Use6  
   - *Outcome*: Filter adjustments demonstrated to consolidate notifications across teams.

## Action Items
- Follow up on the XSLT-PDF generation query with potential plugin explorations.
- Investigate sys_user_group read-only behavior further, possibly involving ServiceNow support.
- Encourage sharing of additional integration workflows (e.g., Jira-SNOW) for broader community benefit. 

---  
*This newsletter summarizes key discussions and actionable items from the Developer forum on ServiceNow Community as of May 09, 2026.*