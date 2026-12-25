# Why I stopped reaching for microservices

Small teams often split a system long before they need to. I think that is a mistake,
and this post explains why.

## The cost nobody counts

Every new service brings its own deployment, monitoring and failure modes. A function
call that could not fail now can.

## What to do instead

Start with one application and clear module boundaries. Split when a real limit
appears, not when a diagram looks tidier.
