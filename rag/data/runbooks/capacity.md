# CPU saturation and scaling
Confirm that the high CPU belongs to the affected instance and compare request rate with its previous hour. Review the 15-, 30-, and 60-minute forecasts. Sustained CPU above 90 percent and rising requests warrant a scaling review. Check resource requests and available capacity before approving a HorizontalPodAutoscaler.

# Post-rollout verification
Record the actual deployment time. Wait for a complete post-rollout minute before comparing CPU with the pre-change observation. Re-run the forecast and check whether the anomaly persists. If the change causes a regression, revert the reviewed commit and redeploy the previous configuration.
