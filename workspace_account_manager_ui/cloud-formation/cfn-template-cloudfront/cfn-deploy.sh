# Copyright 2021 Amazon.com, Inc. or its affiliates. All Rights Reserved.
#
# Builders
# Carlos Ramos: @carrams

#This shell scripts provides parameters, packages and deploys the CloudFormation template

#Deployment bucket
DeploymentBucket="ctds-brh-website-cloudfront"

#Region. The CloudFront ACM certificate must be in us-east-1, and so must the WAF web ACL
#(CLOUDFRONT scope) that this stack creates when WebAclArn is empty.
Region="us-east-1"

#Parameters
AcmCertificate="arn:aws:acm:us-east-1:707767160287:certificate/520ede2f-fc82-4bb9-af96-4b4af7deabbd"
WebsiteBucketName="ctds-brh-website"
DomainName="brh-test.planx-pla.net"
AlternateDomainName="www.brh-test.planx-pla.net"
DefaultTTL="0"
MaxTTL="0"
MinTTL="0"
PriceClass="PriceClass_All"

#WAF. Leave WebAclArn empty to have the stack create a web ACL (WafRuleAction and WafRateLimit
#then apply). To reuse an existing one, set it to a CLOUDFRONT-scope web ACL ARN in this account,
#e.g. arn:aws:wafv2:us-east-1:<account>:global/webacl/<name>/<id>. A REGIONAL web ACL (such as the
#gen3-terraform commons waf_arn output) cannot be attached to CloudFront.
WebAclArn=""
WafRuleAction="Block"
WafRateLimit="2000"

#Packaging
aws cloudformation package  \
    --region ${Region} \
    --template-file CloudFront.yaml \
    --s3-bucket ${DeploymentBucket} \
    --output-template-file packaged.yaml

#Deployment
aws cloudformation deploy  \
    --region ${Region} \
    --stack-name BRHStack \
    --template-file packaged.yaml \
    --parameter-overrides \
        AcmCertificate=${AcmCertificate} \
        WebsiteBucketName=${WebsiteBucketName} \
        DomainName=${DomainName} \
        AlternateDomainName=${AlternateDomainName} \
        DefaultTTL=${DefaultTTL} \
        MaxTTL=${MaxTTL} \
        MinTTL=${MinTTL} \
        PriceClass=${PriceClass} \
        "WebAclArn=${WebAclArn}" \
        WafRuleAction=${WafRuleAction} \
        WafRateLimit=${WafRateLimit}
