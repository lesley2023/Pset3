Please help me write a Python script to perform the PCA and factor regressions in Question 1(e) of Problem Set 3.

1. Read the local datasets:
   "data/25_Portfolios_5x5.csv"
   "data/F-F_Research_Data_Factors.csv"

   These paths are relative to the Pset3 directory.

   From 25_Portfolios_5x5.csv, extract only the section titled
   "Average Value Weighted Returns -- Monthly".
   Locate the section by its title and read its header and consecutive monthly observations.
   From F-F_Research_Data_Factors.csv, extract only the monthly observations for Mkt-RF, SMB, HML, and RF. Exclude the annual section.
   Parse dates in YYYYMM format and align the two datasets by year and month, keeping only overlapping observations.
   Both current files contain monthly observations from July 1926 through September 2026. Verify the sample dates and observation count.
2. Calculate the monthly excess returns for each of the 25 portfolios:
   xR_{j,t} = R_{j,t} - RF_t.

   Let xR_t be the 25 × 1 vector of portfolio excess returns.
   Mkt-RF is already an excess return, and SMB and HML are long-short factor returns. Do not subtract RF from these three factors again.
3. Estimate the first three principal components using the covariance matrix of the 25 portfolio excess returns.

   Calculate:
   \hat\mu = (1/T) \sum_{t=1}^T xR_t,
   \hat\Sigma = (1/T) \sum_{t=1}^T
   (xR_t - \hat\mu)(xR_t - \hat\mu)'.

   Use divisor T (ddof=0).
   Do not standardize the individual portfolio returns to unit variance.

   Apply eigenvalue decomposition:
   \hat\Sigma = V\Lambda V'.

   Sort the eigenvalues in descending order and retain the first three eigenvectors v_1, v_2, and v_3.

   Construct the corresponding portfolio return series:
   p_{k,t} = v_k'xR_t,   k = 1, 2, 3.

   Use demeaned returns to estimate the covariance matrix, but apply the estimated eigenvectors to the original excess returns when constructing p_{k,t}. Do not use mean-zero PCA scores directly in the subsequent regressions.

   Since eigenvector signs are arbitrary, use a reproducible sign convention: make the largest absolute entry of each eigenvector positive. Report the convention.
4. Normalize each PC to have the same sample volatility as Mkt-RF:
   PC_{k,t} = p_{k,t} × \hat\sigma_{Mkt-RF}/\hat\sigma_{p_k}.

   Calculate all standard deviations using ddof=0 and the same estimation sample.

   Verify that the three normalized PCs have the same volatility as Mkt-RF and approximately zero pairwise sample covariance.

   Report the explained-variance ratio of each PC:
   EVR_k = \lambda_k / \sum_{j=1}^{25}\lambda_j,
   and the cumulative explained-variance ratio of the first three PCs.
5. For each normalized PC, estimate the market-factor regression:
   PC_{k,t} = \alpha_k + \beta_{M,k}(Mkt-RF)_t + \varepsilon_{k,t},
   k = 1, 2, 3.

   Include an intercept and estimate the coefficients using OLS.
   Report \hat\alpha_k, \hat\beta_{M,k}, their Newey–West t-statistics, and the adjusted R-squared.
6. For each normalized PC, estimate the multivariate FF3 regression:
   PC_{k,t} = \alpha_k

   + \beta_{M,k}(Mkt-RF)_t
   + \beta_{H,k}HML_t
   + \beta_{S,k}SMB_t
   + \varepsilon_{k,t}.

   Include an intercept and estimate the coefficients using OLS.
   Report \hat\alpha_k, all three estimated betas, their Newey–West t-statistics, and the adjusted R-squared.
7. Use Newey and West (1987, 1994) HAC standard errors for all six regressions.

   Use the Bartlett weighting function:
   w_\ell = 1 - \ell/(L+1).

   Select the bandwidth using the Newey and West (1994) data-driven procedure, rather than an arbitrary fixed lag length or a sample-size-only rule of thumb.

   Inspect the existing Pset2 Newey–West implementation and reuse it if appropriate for OLS regressions. For regression HAC estimation, use the vector of OLS score contributions:
   g_t = z_t \hat\varepsilon_t,
   where z_t contains the intercept and regressors.
   Do not select the regression bandwidth using the residual series alone.

   Clearly document the bandwidth-selection implementation, autocovariance denominator, rounding convention, prewhitening choice, and finite-sample correction. Report the selected lag length for each regression.

   Calculate each t-statistic as:
   t_{\hat\theta} = \hat\theta / SE_{NW}(\hat\theta).
8. Generate a results table with two panels:
   Panel A: Market-factor regressions.
   Panel B: FF3 regressions.

   Use one column for each PC.
   Report coefficient estimates with Newey–West t-statistics in parentheses beneath them.
   Include adjusted R-squared, the number of observations, and the selected HAC lag length.

   Report alpha in percent per month and label its units clearly.
   Report betas in their usual units.
   Round coefficient estimates and t-statistics to four decimal places.

   Save the table in CSV and LaTeX formats.
   Also save the normalized PC return series, final PC portfolio weights, eigenvalues, and explained-variance ratios.
9. Based on the actual results, briefly explain:

   - How well the market factor explains each PC.
   - Whether adding SMB and HML improves adjusted R-squared.
   - Whether the estimated alphas become smaller or statistically insignificant.
   - How these findings motivate the Fama–French 3-Factor model.

   Distinguish explaining return variation from explaining average returns.
   Do not assume that PC2 corresponds to SMB or PC3 corresponds to HML; interpret their exposures using the regression results.

   Discuss the conceptual limitations of this motivation:
   PCA identifies high-variance directions rather than necessarily priced risks; explaining returns with factors does not establish an economic risk mechanism; and common variation alone does not distinguish risk compensation from mispricing.
   Also mention that the test portfolios are themselves sorted on size and book-to-market.

Please keep the code straightforward and use pandas, numpy, and statsmodels, with scipy if needed. Reuse suitable existing functions where possible. Save the script and outputs within the Pset3 directory, preserve existing files, and provide the command needed to reproduce the results.
