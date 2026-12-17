# AWS Feeds Data Collection Module

## Overview

The AWS Feeds module collects public AWS news feeds into Athena. It feeds the **AWS News Feeds** dashboard in the [CID framework](https://github.com/aws-solutions-library-samples/cloud-intelligence-dashboards-framework) (`dashboards/aws-feeds/`).

**Schedule:** Daily (`ScheduleFrequent`, configurable)
**Collection scope:** The Data Collection account only. The feeds are public, so no linked-account permissions are needed.
**Output:** Five Athena tables in the `optimization_data` database

| Feed | Source | Table |
|---|---|---|
| What's New | `https://aws.amazon.com/about-aws/whats-new/recent/feed/` | `aws_feeds_whats_new` |
| CID news | `https://cid.workshops.aws.dev/feed/cloud-intelligence-dashboards.rss` | `aws_cid_feeds_whats_new` |
| AWS blogs | `https://aws.amazon.com/blogs/<blog>/feed/` for every blog in `AWSFeedsBlogSlugs` | `aws_feeds_blog_post` |
| AWS YouTube channel | `https://www.youtube.com/feeds/videos.xml?channel_id=UCd6MoB9NC6uYN2grvUNT-Zg` | `aws_feeds_youtube` |
| Security bulletins | `https://aws.amazon.com/security/security-bulletins/rss/feed/` | `aws_feeds_security_bulletin` |

Each feed has its own Lambda function, Step Function, Glue crawler and schedule.

## Blog posts

### Which blogs are collected

The Blog Post Lambda reads one RSS feed per blog, `https://aws.amazon.com/blogs/<blog>/feed/`, for every name in the `AWSFeedsBlogSlugs` parameter. The name is the part after `/blogs/` in the blog URL, for example `big-data` for `https://aws.amazon.com/blogs/big-data/`.

The default lists `aws` (the AWS News Blog) and the 47 other English AWS blogs that had a working feed when the list was made. To collect fewer blogs, remove names from the parameter. To collect only the AWS News Blog, as versions before this change did, set it to `aws`.

The list is not discovered automatically. A blog that AWS launches later is collected once its name is added to the parameter.

Not included: the regional-language blogs (for example `aws-brasil`, `aws-spanish`, `china`, `france`, `germany`, `korea`) and the Japan news blog. Their feeds don't use the `/blogs/<blog>/feed/` address.

### How it works

1. For each blog name, the Lambda checks the name (`[a-z0-9-]`), reads the feed from the fixed host `aws.amazon.com`, and rejects feeds that contain XML entity or include declarations.
2. It writes one row per post and category, with a `blog` column holding the blog name.
3. It stores one file per blog and day, `blog_post.jsonl` for the AWS News Blog (the same name earlier versions used) and `blog_post_<blog>.jsonl` for the others, and **merges** new rows into the file already stored (key: link and category). Posts that have dropped out of the feed are kept.
4. One feed that fails doesn't stop the others. The Lambda result lists `blogs_collected`, `blogs_failed`, `blogs_deferred` (skipped because the Lambda was close to its timeout; collected on the next run) and `invalid_slugs`.

### No backfill

AWS blog feeds return only the newest 10 to 20 posts and ignore paging parameters. History starts when the module is deployed (or when a blog is added to the list) and grows with each daily run.

### S3 layout

```
s3://<data-bucket>/aws-feeds/aws-feeds-blog-post/
  year=YYYY/month=MM/day=DD/
    blog_post.jsonl              # AWS News Blog
    blog_post_<blog>.jsonl       # every other blog
```

### Table `aws_feeds_blog_post`

| Column | Type | Notes |
|---|---|---|
| `title` | string | |
| `link` | string | Post URL |
| `description` | string | Summary from the feed |
| `date` | string | Publication time, `YYYY-MM-DDTHH:MM:SSZ` |
| `creator` | string | Author, when the feed has one |
| `category` | string | One row per category of the post |
| `blog` | string | Blog name. Empty in files written before this column was added; the AWS News Blog file gets it on the next merge |
| `year`, `month`, `day` | string | Partitions, from the publication date |

A post with several categories has several rows. Count distinct `link` values to count posts.

## Deployment

Set `IncludeAWSFeedsModule` to `yes` in the Data Collection stack.

| Parameter (main stack) | Default | Description |
|---|---|---|
| `IncludeAWSFeedsModule` | `no` | Deploys the module |
| `AWSFeedsBlogSlugs` | 48 blogs, see above | Comma-separated blog names to collect |
| `ScheduleFrequent` | `rate(1 day)` | Schedule for all five feeds |

### Permissions

The Lambda role can write to the data bucket, read and list the files under `aws-feeds/aws-feeds-blog-post/` (to merge them; without list permission S3 reports a file that doesn't exist yet as access denied) and, when `DataBucketsKmsKeysArns` is set, use those keys (`kms:GenerateDataKey`, `kms:Decrypt`).

### Upgrading

No action is needed. After the upgrade the next run collects every blog in `AWSFeedsBlogSlugs`, and the crawler adds the `blog` column to `aws_feeds_blog_post`. Existing AWS News Blog files keep their name, so no rows are duplicated.

## Data stored

The module stores public AWS content only: titles, links, summaries, authors and categories from public feeds. It stores no customer data.
